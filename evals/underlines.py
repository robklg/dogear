"""The search for underlines: the photos with their key, the matching and a run.

The photos show pages of real books (EVAL-004). They are read from a directory
that the person names. A request is labelled by the number of its photo, and no
message holds a file name, a path or a word of the key.
"""

import statistics
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

from pydantic import ValidationError

from dogear_domain.reading import quoted_words
from dogear_worker.underline_instructions import (
    DEFAULT_MODEL,
    EFFORT,
    MAX_TOKENS,
    UNDERLINES,
    UnderlineAnswer,
)
from evals.cases import Record
from evals.models import HAIKU, SONNET, Request
from evals.session import Row, Session, together
from evals.underline_decision import (
    REPETITIONS,
    Repetition,
    UnderlineStanding,
    choose,
    joins_lines,
)

# The model that reads the pages, and a larger one, because a faint line may need it.
MODELS = (HAIKU, SONNET)
KEY_FILE = "key.json"
# The fewest words of an entry that goes on over a line end.
LEAST_OVER_LINE_END = 2
MEDIA_TYPES = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
}


class PhotosError(Exception):
    """Why no run starts: one line, without a file name, a path or a word of the key."""


class KeyedPhoto(Record):
    file: str
    underlined: tuple[str, ...]
    faint: tuple[str, ...]
    # The entries of `underlined` that go on over a line end.
    over_line_end: tuple[str, ...] = ()


class Key(Record):
    photos: tuple[KeyedPhoto, ...]


@dataclass(frozen=True)
class Photo:
    number: int
    media_type: str
    content: bytes = field(repr=False)
    underlined: tuple[str, ...] = field(repr=False)
    faint: tuple[str, ...] = field(repr=False)
    over_line_end: tuple[str, ...] = field(default=(), repr=False)

    @property
    def label(self) -> str:
        return f"photo {self.number}"


def _key_of(directory: Path) -> Key:
    broken = (
        f"{KEY_FILE} is broken: it lists photos, each with file, underlined and faint, and "
        "in over_line_end only entries of underlined with two words or more."
    )
    try:
        key = Key.model_validate_json((directory / KEY_FILE).read_bytes())
    except FileNotFoundError:
        raise PhotosError(f"{KEY_FILE} is missing in the directory of PHOTOS.") from None
    except OSError:
        raise PhotosError(f"{KEY_FILE} cannot be read.") from None
    except ValidationError:
        # The fault of the validation quotes the key, so it is left out.
        raise PhotosError(broken) from None
    entries = [entry for photo in key.photos for entry in (*photo.underlined, *photo.faint)]
    if not key.photos or not all(map(quoted_words, entries)):
        raise PhotosError(broken)
    if any(
        entry not in photo.underlined or len(quoted_words(entry)) < LEAST_OVER_LINE_END
        for photo in key.photos
        for entry in photo.over_line_end
    ):
        raise PhotosError(broken)
    return key


def _photo(directory: Path, number: int, keyed: KeyedPhoto) -> Photo:
    name = keyed.file
    if name != Path(name).name or "\\" in name or name in {"", ".."}:
        raise PhotosError(f"The file of photo {number} is a path, and a name is asked.")
    media_type = MEDIA_TYPES.get(Path(name).suffix.lower())
    if media_type is None:
        raise PhotosError(f"The file of photo {number} is no JPEG, PNG or WebP.")
    try:
        content = (directory / name).read_bytes()
    except OSError:
        raise PhotosError(f"The file of photo {number} is missing or cannot be read.") from None
    return Photo(number, media_type, content, keyed.underlined, keyed.faint, keyed.over_line_end)


def load_photos(named: str) -> tuple[Photo, ...]:
    if not named:
        raise PhotosError("PHOTOS is not set: name the directory of the photos and their key.")
    directory = Path(named)
    if not directory.is_dir():
        raise PhotosError("PHOTOS names no directory.")
    key = _key_of(directory)
    return tuple(_photo(directory, number, keyed) for number, keyed in enumerate(key.photos, 1))


@dataclass(frozen=True)
class Matched:
    """The words of one photo, or of several, as they were found."""

    found: int = 0
    missed: int = 0
    faint_found: int = 0
    faint: int = 0
    false_finds: int = 0
    # The entries over a line end that are one find with exactly their words.
    joined: int = 0


def matched(
    underlined: Sequence[str],
    faint: Sequence[str],
    finds: Sequence[str],
    over_line_end: Sequence[str] = (),
) -> Matched:
    """Compare what a model found on a photo with its key, as `underline_decision.py` says."""
    said = {words for find in finds if (words := tuple(quoted_words(find)))}
    marked = [tuple(quoted_words(entry)) for entry in underlined]
    faintly = [tuple(quoted_words(entry)) for entry in faint]

    def words_found(entries: Sequence[tuple[str, ...]]) -> int:
        return sum(
            len(entry)
            for entry in entries
            if entry in said or all((word,) in said for word in entry)
        )

    entries = [*marked, *faintly]
    allowed = {*entries, *((word,) for entry in entries if len(entry) > 1 for word in entry)}
    found, faint_found = words_found(marked), words_found(faintly)
    return Matched(
        found=found,
        missed=sum(map(len, marked)) - found,
        faint_found=faint_found,
        faint=sum(map(len, faintly)),
        false_finds=len(said - allowed),
        joined=sum(tuple(quoted_words(entry)) in said for entry in over_line_end),
    )


def request_of(model: str, photo: Photo) -> Request:
    """The request of the worker: the photo and the text after it, without a system text."""
    return Request(
        model,
        EFFORT,
        "",
        UNDERLINES,
        UnderlineAnswer,
        MAX_TOKENS,
        image=photo.content,
        media_type=photo.media_type,
    )


@dataclass(frozen=True)
class Read:
    """What one model said of one photo in one repetition."""

    model: str
    repetition: int
    photo: Photo
    row: Row


def _repetition(number: int, reads: Sequence[Read]) -> Repetition:
    held: list[tuple[Photo, Matched]] = []
    seconds: list[float] = []
    for read in reads:
        answer = read.row.parsed(UnderlineAnswer)
        if answer is not None:
            photo = read.photo
            found = matched(photo.underlined, photo.faint, answer.words, photo.over_line_end)
            held.append((photo, found))
            seconds.append(read.row.seconds)
    return Repetition(
        number=number,
        to_find=sum(one.found + one.missed for _, one in held),
        found=sum(one.found for _, one in held),
        faint=sum(one.faint for _, one in held),
        faint_found=sum(one.faint_found for _, one in held),
        false_finds=sum(one.false_finds for _, one in held),
        false_on_unmarked=sum(
            one.false_finds for photo, one in held if not (photo.underlined or photo.faint)
        ),
        unanswered=len(reads) - len(held),
        median_seconds=statistics.median(seconds) if seconds else 0.0,
        longest_seconds=max(seconds, default=0.0),
        cost=sum(read.row.cost for read in reads),
        over_line_end=sum(len(photo.over_line_end) for photo, _ in held),
        joined=sum(one.joined for _, one in held),
    )


@dataclass
class UnderlineResults:
    bound: float
    photos: int
    reads: list[Read]
    spent: float = 0.0
    stopped: bool = False
    # What the service said to a request that it rejected.
    rejected: str = ""

    @property
    def rows(self) -> list[Row]:
        return [read.row for read in self.reads]

    def standings(self) -> list[UnderlineStanding]:
        standings: list[UnderlineStanding] = []
        for model in MODELS:
            reads = [read for read in self.reads if read.model == model]
            repetitions = tuple(
                _repetition(number, once)
                for number in range(1, REPETITIONS + 1)
                if (once := [read for read in reads if read.repetition == number])
            )
            cost = sum(read.row.cost for read in reads) / len(reads) if reads else 0.0
            standings.append(UnderlineStanding(model, repetitions, cost))
        return standings

    def choice(self) -> UnderlineStanding | None:
        """The winner of a run that is complete."""
        return None if self.stopped else choose(self.standings())

    def joins(self) -> bool | None:
        """The second rule for the model of the worker, in a run that is complete."""
        if self.stopped:
            return None
        (held,) = (one for one in self.standings() if one.model == DEFAULT_MODEL)
        return joins_lines(held)


async def evaluate_underlines(session: Session, photos: Sequence[Photo]) -> UnderlineResults:
    async def read(model: str, repetition: int, photo: Photo) -> Read:
        row = await session.ask(photo.label, request_of(model, photo), repetition)
        return Read(model, repetition, photo, row)

    # Photo by photo, so that a run that stops at its bound compares equals.
    reads = await together(
        [
            read(model, repetition, photo)
            for repetition in range(1, REPETITIONS + 1)
            for photo in photos
            for model in MODELS
        ]
    )
    return UnderlineResults(
        bound=session.bound,
        photos=len(photos),
        reads=reads,
        spent=session.spent,
        stopped=session.stopped,
        rejected=session.rejected,
    )
