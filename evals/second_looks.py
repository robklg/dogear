"""The second look at a page that was called cut off: the targets, a run and its measures.

The photos show pages of real books (EVAL-004). They are read from a directory
that the person names, with `page-edges.json` as their key: where the text of
each page lies, so that a picture that cuts it is known to cut it. A label names
the number of the photo, the place of the page and the kind of picture, and no
message holds a file name, a path or a word of a page. Each picture is first
read as the worker reads a photo, and each candidate then looks a second time.
"""

import math
import statistics
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, ValidationError, model_validator

from dogear_domain.reading import quoted_words
from dogear_worker import page_instructions as worker
from dogear_worker.page_reading import SECOND_LOOK_SECONDS, checked
from dogear_worker.ports import BrokenOutput, PageRead, PagesRead
from dogear_worker.second_look_instructions import (
    MAX_TOKENS,
    PagePlace,
    SecondLook,
    finds_whole,
    place_of,
    second_look_at,
)
from dogear_worker_contract.page_reading import ReadPage
from evals.cases import Record
from evals.models import HAIKU, OPUS, SONNET, Effort, Request
from evals.page_pictures import Box, PictureError, Pictures
from evals.page_variants import PRESENT
from evals.pages import Language, Share, View, file_of, named_directory
from evals.pages import request_of as page_request
from evals.second_look_decision import Standing, choose
from evals.session import Row, Session, together
from evals.underlines import PhotosError

KEY_FILE = "page-edges.json"
# The order of the sides of a box, and of the choice of a side.
SIDES = ("left", "top", "right", "bottom")
# Left and top are the first of a box, so a cut moves them up, and the others down.
INWARD = (1, 1, -1, -1)
# How far a region that ends close to the text stays from it, as a share of its width.
CLOSE_MARGIN = 0.025
# How far above the page number below the text a region ends, in lines.
ABOVE_NUMBER = 0.1
# How deep a cut goes into the text: a share of its width, and a number of lines.
SHALLOW = (0.03, 0.8)
MIDDLE = (0.10, 2.8)
# A third of the width or the height of the text.
THIRD = 1 / 3
WHOLE_PICTURE: Box = (0.0, 0.0, 1.0, 1.0)

type Side = Literal["left", "top", "right", "bottom"]
type Kind = Literal["photo", "close", "side", "shallow", "middle", "third"]
type Sides = tuple[Share, Share, Share, Share]

WHOLE_KINDS: tuple[Kind, ...] = ("photo", "close", "side")
CUT_KINDS: tuple[Kind, ...] = ("shallow", "middle", "third")


@dataclass(frozen=True)
class Candidate:
    name: str
    model: str
    effort: Effort


CANDIDATES = (
    Candidate("opus, low", OPUS, "low"),
    Candidate("sonnet, low", SONNET, "low"),
    Candidate("haiku, medium", HAIKU, "medium"),
)


def _has_a_size(box: Box) -> bool:
    left, top, right, bottom = box
    return left < right and top < bottom


def _within(inner: Box, outer: Box) -> bool:
    return (
        outer[0] <= inner[0]
        and outer[1] <= inner[1]
        and inner[2] <= outer[2]
        and inner[3] <= outer[3]
    )


class KeyedPage(Record):
    place: PagePlace
    number: Annotated[int, Field(ge=1)] | None
    # The smallest box that holds all body text.
    text: Sides
    # A cut at an edge of this box touches each full line, and the first and last line.
    inner: Sides
    # The height from one line to the next.
    line: Annotated[float, Field(gt=0, le=1)]
    # The page with its margins and what is around it, without text of the other page.
    around: Sides
    number_at: Share | None
    # The sides at which a region can end in the margin close to the text.
    close: Annotated[tuple[Side, ...], Field(min_length=1)]
    # Whether cuts are made of this page.
    cut: bool

    @model_validator(mode="after")
    def boxes_lie_in_each_other(self) -> KeyedPage:
        if not (
            all(map(_has_a_size, (self.text, self.inner, self.around)))
            and _within(self.inner, self.text)
            and _within(self.text, self.around)
        ):
            raise ValueError("no boxes")
        return self


class KeyedPhoto(Record):
    file: str
    language: Language
    pages: Annotated[tuple[KeyedPage, ...], Field(min_length=1, max_length=2)]

    @model_validator(mode="after")
    def places_are_in_order(self) -> KeyedPhoto:
        if tuple(page.place for page in self.pages) not in {("only",), ("left", "right")}:
            raise ValueError("no places")
        return self


class Key(Record):
    photos: Annotated[tuple[KeyedPhoto, ...], Field(min_length=1)]


@dataclass(frozen=True)
class Target:
    """A picture with one page of which it is known whether it cuts the text."""

    photo: int
    page: KeyedPage
    kind: Kind
    # The side that is cut, or the one side at which a region ends.
    side: str
    # None: the whole photo.
    box: Box | None
    # Whether the picture shows both pages of a spread.
    spread: bool
    language: str
    content: bytes = field(repr=False)

    @property
    def cut(self) -> bool:
        return self.kind in CUT_KINDS

    @property
    def label(self) -> str:
        side = f" {self.side}" if self.side else ""
        return f"photo {self.photo} {self.page.place}, {self.kind}{side}"


@dataclass(frozen=True)
class _Wanted:
    page: KeyedPage
    kind: Kind
    side: str
    box: Box | None
    spread: bool


def _boxed(edges: Sequence[float]) -> Box:
    left, top, right, bottom = edges
    return (left, top, right, bottom)


def _closed(page: KeyedPage, sides: Sequence[str]) -> Box:
    """`around`, ended close to the text at these sides."""
    left, top, right, bottom = page.text
    margin = CLOSE_MARGIN * (right - left)
    ends = [left - margin, top - page.line, right + margin, bottom + page.line]
    if page.number_at is not None:
        ends[3] = min(ends[3], page.number_at - ABOVE_NUMBER * page.line)
    edges = list(page.around)
    for at, name in enumerate(SIDES):
        if name in sides:
            # A region never goes outside `around`.
            keep = max if INWARD[at] > 0 else min
            edges[at] = keep(ends[at], page.around[at])
    return _boxed(edges)


def _depth(page: KeyedPage, kind: Kind, at: int) -> float:
    across = at % 2 == 0
    size = page.text[2] - page.text[0] if across else page.text[3] - page.text[1]
    if kind == "third":
        return THIRD * size
    share, lines = SHALLOW if kind == "shallow" else MIDDLE
    return share * size if across else lines * page.line


def _cut_box(page: KeyedPage, kind: Kind, at: int, base: Box) -> Box:
    edges = list(base)
    edges[at] = page.inner[at] + INWARD[at] * _depth(page, kind, at)
    return _boxed(edges)


def _spread_of(pages: Sequence[KeyedPage]) -> Box:
    first, second = (page.around for page in pages)
    return (
        min(first[0], second[0]),
        min(first[1], second[1]),
        max(first[2], second[2]),
        max(first[3], second[3]),
    )


def _wholes(n: int, page: KeyedPage, *, spread: bool) -> list[_Wanted]:
    # The side `n % 4`, or the next one in the order that `close` holds.
    side = next(name for at in range(4) if (name := SIDES[(n + at) % 4]) in page.close)
    return [
        _Wanted(page, "photo", "", None, spread),
        _Wanted(page, "close", "", _closed(page, page.close), spread=False),
        _Wanted(page, "side", side, _closed(page, (side,)), spread=False),
    ]


def _cuts(n: int, page: KeyedPage, pages: Sequence[KeyedPage]) -> list[_Wanted]:
    wanted: list[_Wanted] = []
    for at, side in enumerate(SIDES):
        # The outer edge of a spread: the second look is asked for one of two pages.
        outer = (page.place, side) in {("left", "left"), ("right", "right")}
        base = _spread_of(pages) if outer else page.around
        wanted.append(
            _Wanted(page, "shallow", side, _cut_box(page, "shallow", at, base), spread=outer)
        )
    deeper: tuple[tuple[Kind, tuple[int, ...]], ...] = (("middle", (1, 3)), ("third", (2,)))
    for kind, turns in deeper:
        wanted += [
            _Wanted(page, kind, side, _cut_box(page, kind, at, page.around), spread=False)
            for at, side in enumerate(SIDES)
            if (n + at) % 4 in turns
        ]
    return wanted


def _key_of(directory: Path) -> Key:
    try:
        return Key.model_validate_json((directory / KEY_FILE).read_bytes())
    except FileNotFoundError:
        raise PhotosError(f"{KEY_FILE} is missing in the directory of PHOTOS.") from None
    except OSError:
        raise PhotosError(f"{KEY_FILE} cannot be read.") from None
    except ValidationError:
        # The fault of the validation quotes the key, so it is left out.
        raise PhotosError(
            f"{KEY_FILE} is broken: it has photos, each with file, language and pages, "
            "as `evals/second_looks.py` reads them."
        ) from None


async def load_targets(named: str, pictures: Pictures) -> tuple[Target, ...]:
    """Every target of a run, with its picture made before the first request."""
    directory = named_directory(named)
    key = _key_of(directory)
    files = [file_of(directory, number, one.file) for number, one in enumerate(key.photos, 1)]
    targets: list[Target] = []
    made: dict[tuple[int, Box | None], bytes] = {}
    n = 0
    for number, (photo, keyed) in enumerate(zip(files, key.photos, strict=True), 1):
        for page in keyed.pages:
            n += 1
            wanted = _wholes(n, page, spread=len(keyed.pages) > 1)
            if page.cut:
                wanted += _cuts(n, page, keyed.pages)
            for one in wanted:
                if (number, one.box) not in made:
                    try:
                        made[number, one.box] = await pictures.picture(photo, 0, one.box)
                    except PictureError:
                        raise PhotosError(
                            f"The file of photo {number} cannot be converted."
                        ) from None
                targets.append(
                    Target(
                        number,
                        one.page,
                        one.kind,
                        one.side,
                        one.box,
                        one.spread,
                        keyed.language,
                        made[number, one.box],
                    )
                )
    return tuple(targets)


def reading_request(target: Target) -> Request:
    """The first reading: the request of the worker."""
    return page_request(PRESENT, View(target.photo, 0, 0, target.language, (), target.content))


def request_of(candidate: Candidate, place: PagePlace, content: bytes) -> Request:
    """The second look as the worker asks it: the photo, the question after it, no system text."""
    return Request(
        candidate.model,
        candidate.effort,
        "",
        second_look_at(place),
        SecondLook,
        MAX_TOKENS,
        image=content,
        media_type="image/jpeg",
    )


def pages_of(row: Row) -> list[ReadPage] | None:
    """The pages of a first reading as the worker takes them; None without a usable one."""
    said = row.parsed(worker.Transcription)
    if said is None:
        return None
    pages = tuple(
        PageRead(page.number, page.text, page.framing, page.legibility) for page in said.pages
    )
    answer = checked(PagesRead(pages=pages, model_id=row.served_model))
    return None if isinstance(answer, BrokenOutput) else list(answer.pages)


@dataclass(frozen=True)
class First:
    """What the first reading says of the page of a target."""

    flagged: bool
    # Whether the page was read.
    found: bool
    # The place that the second look is asked about.
    place: PagePlace


def _index_of(target: Target, pages: Sequence[ReadPage]) -> int | None:
    number = target.page.number
    numbered = next(
        (at for at, page in enumerate(pages) if number is not None and page.number == number), None
    )
    if not target.spread:
        if len(pages) == 1:
            return 0
        if numbered is not None or not pages:
            return numbered
        return max(range(len(pages)), key=lambda at: len(quoted_words(pages[at].text)))
    if len(pages) == 1:
        return numbered
    at = 0 if target.page.place == "left" else 1
    return at if at < len(pages) else None


def first_of(target: Target, pages: Sequence[ReadPage] | None) -> First:
    at = None if pages is None else _index_of(target, pages)
    if pages is None or at is None:
        place: PagePlace = target.page.place if target.spread else "only"
        return First(flagged=False, found=False, place=place)
    return First(flagged=pages[at].framing != "whole", found=True, place=place_of(at, len(pages)))


@dataclass(frozen=True)
class Looked:
    """What one candidate answered about one target."""

    candidate: Candidate
    target: Target
    first: First
    row: Row

    @property
    def look(self) -> SecondLook | None:
        """The answer, where it is usable: in the format and about the page that was asked."""
        look = self.row.parsed(SecondLook)
        return look if look is not None and look.page == self.first.place else None

    @property
    def status(self) -> str:
        if self.row.status != "ok":
            return self.row.status
        return "ok" if self.look else "other_page"

    @property
    def called_whole(self) -> bool:
        look = self.look
        return look is not None and finds_whole(look)


def _median(looks: Sequence[Looked]) -> float | None:
    return statistics.median(one.row.seconds for one in looks) if looks else None


def _milliseconds(seconds: float | None) -> int | None:
    """Rounded up; the rounding before it takes off what a float adds."""
    return None if seconds is None else math.ceil(round(seconds * 1000, 3))


@dataclass
class SecondLookResults:
    bound: float
    targets: tuple[Target, ...]
    # The first reading of each picture, by the label of its first target.
    readings: dict[str, Row]
    looks: list[Looked]
    spent: float = 0.0
    stopped: bool = False
    # What the service said to a request that it rejected.
    rejected: str = ""

    @property
    def complete(self) -> bool:
        return (
            not self.stopped
            and len(self.readings) == len({one.content for one in self.targets})
            and len(self.looks) == len(self.targets) * len(CANDIDATES)
        )

    def of(self, candidate: Candidate) -> list[Looked]:
        return [one for one in self.looks if one.candidate == candidate]

    def usable(self, candidate: Candidate) -> list[Looked]:
        return [one for one in self.of(candidate) if one.look]

    def median(self, candidate: Candidate, kind: Kind | None = None) -> float | None:
        """The median wait of the usable answers, of one kind of target or of all."""
        return _median(
            [one for one in self.usable(candidate) if kind is None or one.target.kind == kind]
        )

    def slow(self, candidate: Candidate) -> tuple[int, int]:
        """The usable answers that the worker would not wait for.

        And of them the flagged whole pages that are called whole: marks that a
        reader would still see. Neither count takes part in the rule.
        """
        slow = [one for one in self.usable(candidate) if one.row.seconds > SECOND_LOOK_SECONDS]
        taken = sum(not one.target.cut and one.first.flagged and one.called_whole for one in slow)
        return len(slow), taken

    def standing(self, candidate: Candidate) -> Standing:
        usable = self.usable(candidate)
        cut = [one for one in usable if one.target.cut]
        flagged_cut = [one for one in cut if one.first.flagged]
        flagged_whole = [one for one in usable if not one.target.cut and one.first.flagged]
        return Standing(
            name=candidate.name,
            cut=len(cut),
            cut_called_whole=sum(one.called_whole for one in cut),
            flagged_cut=len(flagged_cut),
            flagged_cut_called_whole=sum(one.called_whole for one in flagged_cut),
            flagged_whole=len(flagged_whole),
            flagged_whole_called_whole=sum(one.called_whole for one in flagged_whole),
            asked=len(self.of(candidate)),
            usable=len(usable),
            median_ms=_milliseconds(self.median(candidate)),
            cost=sum(one.row.cost for one in self.of(candidate)),
        )

    def choice(self) -> Standing | None:
        return choose([self.standing(one) for one in CANDIDATES], complete=self.complete)


async def evaluate_second_looks(session: Session, targets: Sequence[Target]) -> SecondLookResults:
    # One request for each picture, also where two targets show it.
    pictures: dict[bytes, Target] = {}
    for target in targets:
        _ = pictures.setdefault(target.content, target)

    async def read(target: Target) -> tuple[str, bytes, Row]:
        label = f"photo {target.photo}" if target.box is None else target.label
        row = await session.ask(label, reading_request(target))
        return target.label, target.content, row

    readings = await together([read(target) for target in pictures.values()])
    rows = {content: row for _, content, row in readings}

    async def look(candidate: Candidate, target: Target, first: First) -> Looked:
        request = request_of(candidate, first.place, target.content)
        row = await session.ask(target.label, request)
        return Looked(candidate, target, first, row)

    # Target by target, so that a run that stops at its bound compares equals.
    looks = await together(
        [
            look(candidate, target, first_of(target, pages_of(rows[target.content])))
            for target in targets
            if target.content in rows
            for candidate in CANDIDATES
        ]
    )
    return SecondLookResults(
        bound=session.bound,
        targets=tuple(targets),
        readings={label: row for label, _, row in readings},
        looks=looks,
        spent=session.spent,
        stopped=session.stopped,
        rejected=session.rejected,
    )
