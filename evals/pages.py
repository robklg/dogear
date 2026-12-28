"""The reading of pages: the photos with their key, a run and what it measured.

The photos show pages of real books (EVAL-004). They are read from a directory
that the person names, with `pages.json` as their key. A request is labelled by
the number of its photo, and no message holds a file name, a path or a word of a
page. Each whole photo is read upright and turned to three sides, and each
region of it upright.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from fractions import Fraction
from itertools import permutations
from pathlib import Path
from typing import Annotated

from pydantic import BaseModel, Field, ValidationError, model_validator

from dogear_domain.reading import quoted_words
from dogear_worker import page_instructions as worker
from dogear_worker_contract.page_reading import Framing, Orientation
from evals.cases import Record
from evals.models import HAIKU, Request
from evals.page_decision import (
    REPETITIONS,
    Decision,
    Repetition,
    Standing,
    Turning,
    Upright,
    decide,
)
from evals.page_pictures import Box, PictureError, Pictures
from evals.page_variants import FRAMING, ORIENTATION, PRESENT, VARIANTS, Variant
from evals.session import Row, Session, together
from evals.underlines import PhotosError

MODEL = HAIKU
KEY_FILE = "pages.json"
# What `sips` turns into the picture that the app sends.
SUFFIXES = frozenset({".jpg", ".jpeg", ".png", ".webp", ".heic", ".heif"})
TURNS = (0, 90, 180, 270)
# The edge at which the top of an upright page lies after a clockwise turn.
EDGES: dict[int, Orientation] = {0: "top", 90: "right", 180: "bottom", 270: "left"}

type Language = Annotated[str, Field(pattern="^[a-z]{2}$")]
type Share = Annotated[float, Field(ge=0, le=1)]


class KeyedPage(Record):
    number: Annotated[int, Field(ge=1)]
    framing: Framing


def _numbers_differ(pages: Sequence[KeyedPage]) -> bool:
    return len({page.number for page in pages}) == len(pages)


class KeyedRegion(Record):
    box: tuple[Share, Share, Share, Share]
    pages: Annotated[tuple[KeyedPage, ...], Field(min_length=1)]

    @model_validator(mode="after")
    def has_a_size(self) -> KeyedRegion:
        left, top, right, bottom = self.box
        if left >= right or top >= bottom or not _numbers_differ(self.pages):
            raise ValueError("no region")
        return self


class KeyedPhoto(Record):
    file: str
    language: Language | None = None
    pages: Annotated[tuple[KeyedPage, ...], Field(min_length=1)]
    regions: tuple[KeyedRegion, ...] = ()

    @model_validator(mode="after")
    def names_each_page_once(self) -> KeyedPhoto:
        if not _numbers_differ(self.pages):
            raise ValueError("a page twice")
        return self


class Key(Record):
    language: Language
    photos: Annotated[tuple[KeyedPhoto, ...], Field(min_length=1)]


@dataclass(frozen=True)
class View:
    """One picture that is read: a whole photo, turned or not, or a region of it."""

    photo: int
    # 0 is the whole photo.
    region: int
    degrees: int
    language: str
    pages: tuple[KeyedPage, ...]
    content: bytes = field(repr=False)

    @property
    def label(self) -> str:
        if self.region:
            return f"photo {self.photo} region {self.region}"
        turned = f" turned {self.degrees}" if self.degrees else ""
        return f"photo {self.photo}{turned}"

    @property
    def is_upright_photo(self) -> bool:
        return not (self.region or self.degrees)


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
            f"{KEY_FILE} is broken: it has a language and photos, each with file and pages."
        ) from None


def _file_of(directory: Path, number: int, name: str) -> Path:
    if name != Path(name).name or "\\" in name or name in {"", ".."}:
        raise PhotosError(f"The file of photo {number} is a path, and a name is asked.")
    photo = directory / name
    if photo.suffix.lower() not in SUFFIXES:
        raise PhotosError(f"The file of photo {number} is no JPEG, PNG, WebP or HEIC.")
    if not photo.is_file():
        raise PhotosError(f"The file of photo {number} is missing or cannot be read.")
    return photo


def _named_directory(named: str) -> Path:
    if not named:
        raise PhotosError("PHOTOS is not set: name the directory of the photos and their key.")
    directory = Path(named)
    if not directory.is_dir():
        raise PhotosError("PHOTOS names no directory.")
    return directory


async def _views_of(
    pictures: Pictures, number: int, photo: Path, keyed: KeyedPhoto, language: str
) -> list[View]:
    wanted: list[tuple[int, int, Box | None, tuple[KeyedPage, ...]]] = [
        (0, degrees, None, keyed.pages) for degrees in TURNS
    ]
    wanted += [(at, 0, region.box, region.pages) for at, region in enumerate(keyed.regions, 1)]
    try:
        return [
            View(
                number,
                region,
                degrees,
                language,
                pages,
                await pictures.picture(photo, degrees, box),
            )
            for region, degrees, box, pages in wanted
        ]
    except PictureError:
        raise PhotosError(f"The file of photo {number} cannot be converted.") from None


async def load_views(named: str, pictures: Pictures) -> tuple[View, ...]:
    """Every picture of a run, made before the first request."""
    directory = _named_directory(named)
    key = _key_of(directory)
    files = [_file_of(directory, number, one.file) for number, one in enumerate(key.photos, 1)]
    views: list[View] = []
    for number, (photo, keyed) in enumerate(zip(files, key.photos, strict=True), 1):
        language = keyed.language or key.language
        views += await _views_of(pictures, number, photo, keyed, language)
    return tuple(views)


class SaidPage(BaseModel):
    """A page of an answer of any variant."""

    number: int | None
    text: str
    framing: str
    legibility: str
    # `present` names none.
    orientation: str = "top"


class Said(BaseModel):
    pages: list[SaidPage]


def request_of(variant: Variant, view: View) -> Request:
    """The request of the worker: the photo and the instructions after it, without a system text."""
    return Request(
        MODEL,
        worker.EFFORT,
        "",
        variant.asked(view.language),
        variant.answer,
        worker.MAX_TOKENS,
        image=view.content,
        media_type="image/jpeg",
    )


@dataclass(frozen=True)
class Read:
    variant: str
    repetition: int
    view: View
    row: Row

    @property
    def pages(self) -> list[SaidPage] | None:
        """The pages of the answer; None where no usable answer came."""
        if self.row.status != "ok":
            return None
        return Said.model_validate_json(self.row.text).pages


def words_of(pages: Iterable[SaidPage]) -> list[str]:
    """The words of the pages by their number; a page without one comes last."""
    ordered = sorted(pages, key=lambda page: (page.number is None, page.number or 0))
    return [word for page in ordered for word in quoted_words(page.text)]


def in_order(reference: Sequence[str], other: Sequence[str]) -> tuple[int, int]:
    """How many words of the reference the other reading has in the same order, and of how many."""
    matcher = SequenceMatcher(None, reference, other, autojunk=False)
    return sum(block.size for block in matcher.get_matching_blocks()), len(reference)


def orientation_of(pages: Iterable[SaidPage]) -> str:
    """The orientation of a photo, as the app takes it: that of all pages with words, else top."""
    named = {page.orientation for page in pages if quoted_words(page.text)}
    one = named.pop() if len(named) == 1 else "top"
    return one if one in EDGES.values() else "top"


def paired(view: View, pages: Sequence[SaidPage]) -> list[tuple[KeyedPage, SaidPage | None]]:
    """Each page of the key with the first page of the answer that has its number."""
    return [
        (keyed, next((page for page in pages if page.number == keyed.number), None))
        for keyed in view.pages
    ]


def extra_pages(view: View, pages: Sequence[SaidPage]) -> int:
    numbers = {page.number for page in view.pages}
    return sum(page.number not in numbers for page in pages)


def share(found: Iterable[tuple[int, int]]) -> Fraction | None:
    counts = list(found)
    words = sum(total for _, total in counts)
    return Fraction(sum(matched for matched, _ in counts), words) if words else None


@dataclass
class PageResults:
    bound: float
    views: tuple[View, ...]
    reads: list[Read]
    spent: float = 0.0
    stopped: bool = False
    # What the service said to a request that it rejected.
    rejected: str = ""

    @property
    def rows(self) -> list[Row]:
        return [read.row for read in self.reads]

    @property
    def complete(self) -> bool:
        asked = len(self.views) * len(VARIANTS) * REPETITIONS
        return not self.stopped and len(self.reads) == asked

    def of(self, variant: str, repetition: int) -> list[Read]:
        return [
            read for read in self.reads if read.variant == variant and read.repetition == repetition
        ]

    def upright(self, variant: str, repetition: int) -> dict[int, list[SaidPage]]:
        """The answered upright photos, by their number."""
        return {
            read.view.photo: pages
            for read in self.of(variant, repetition)
            if read.view.is_upright_photo and (pages := read.pages) is not None
        }

    def noise(self) -> Fraction | None:
        readings = [self.upright(PRESENT.name, number) for number in range(1, REPETITIONS + 1)]
        return share(
            in_order(words_of(first[photo]), words_of(second[photo]))
            for first, second in permutations(readings, 2)
            for photo in first.keys() & second.keys()
        )

    def turned(self, variant: str, repetition: int, degrees: int) -> list[tuple[int, int]]:
        """The words in order of each turned photo against its upright reading."""
        upright = self.upright(variant, repetition)
        return [
            in_order(words_of(upright[read.view.photo]), words_of(pages))
            for read in self.of(variant, repetition)
            if read.view.degrees == degrees
            and read.view.photo in upright
            and (pages := read.pages) is not None
        ]

    def _right(self, reads: Iterable[Read], compared: Iterable[int]) -> Upright:
        held = set(compared)
        pairs = [
            pair
            for read in reads
            if read.view.is_upright_photo and read.view.photo in held
            for pair in paired(read.view, read.pages or [])
        ]
        return Upright(
            numbers=sum(said is not None for _, said in pairs),
            whole=sum(
                keyed.framing == "whole" and said is not None and said.framing == "whole"
                for keyed, said in pairs
            ),
            not_clear=sum(said is None or said.legibility != "clear" for _, said in pairs),
        )

    def turning(self, variant: str, repetition: int) -> Turning:
        reads = [read for read in self.of(variant, repetition) if not read.view.region]
        turned = [read for read in reads if read.view.degrees]
        return Turning(
            turned=len(turned),
            edge_right=sum(
                read.pages is not None and orientation_of(read.pages) == EDGES[read.view.degrees]
                for read in turned
            ),
            called_not_upright=sum(orientation_of(read.pages or []) != "top" for read in turned),
            upright_called_turned=sum(
                orientation_of(read.pages or []) != "top" for read in reads if not read.view.degrees
            ),
        )

    def cut_pages(self, variant: str, repetition: int) -> int:
        return sum(
            keyed.framing == "clipped" and said is not None and said.framing == "clipped"
            for read in self.of(variant, repetition)
            if not read.view.degrees
            for keyed, said in paired(read.view, read.pages or [])
        )

    def _repetition(self, variant: str, number: int) -> Repetition:
        present = self.upright(PRESENT.name, number)
        own = self.upright(variant, number)
        return Repetition(
            number=number,
            own=self._right(self.of(variant, number), present),
            present=self._right(self.of(PRESENT.name, number), present),
            agreement=share(
                in_order(words_of(pages), words_of(own.get(photo, [])))
                for photo, pages in present.items()
            ),
            turning=self.turning(variant, number),
            cut_clipped=self.cut_pages(variant, number),
        )

    def standing(self, variant: str) -> Standing:
        return Standing(
            variant,
            tuple(
                self._repetition(variant, number)
                for number in range(1, REPETITIONS + 1)
                if self.of(variant, number)
            ),
        )

    def decision(self) -> Decision | None:
        """What a complete run chooses."""
        if not self.complete:
            return None
        return decide(self.standing(ORIENTATION.name), self.standing(FRAMING.name), self.noise())


async def evaluate_pages(session: Session, views: Sequence[View]) -> PageResults:
    async def read(variant: Variant, repetition: int, view: View) -> Read:
        row = await session.ask(view.label, request_of(variant, view), repetition)
        return Read(variant.name, repetition, view, row)

    # Picture by picture, so that a run that stops at its bound compares equals.
    reads = await together(
        [
            read(variant, repetition, view)
            for repetition in range(1, REPETITIONS + 1)
            for view in views
            for variant in VARIANTS
        ]
    )
    return PageResults(
        bound=session.bound,
        views=tuple(views),
        reads=reads,
        spent=session.spent,
        stopped=session.stopped,
        rejected=session.rejected,
    )
