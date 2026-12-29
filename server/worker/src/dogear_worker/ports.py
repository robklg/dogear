"""What the assessment worker needs from an LLM provider and from a recogniser."""

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Literal, Protocol, runtime_checkable

from dogear_worker.check_format import Check
from dogear_worker.rewording_instructions import RewordedQuestion
from dogear_worker.second_look_instructions import PagePlace
from dogear_worker.story_note_instructions import StoryNotes
from dogear_worker_contract.assessment import AssessmentRequest
from dogear_worker_contract.raw_answer import RawAnswer


@dataclass(frozen=True, slots=True)
class BrokenOutput:
    """An answer of a model that is not in the format, as the rules that it breaks."""

    rules: tuple[str, ...]
    raw: RawAnswer | None = field(default=None, compare=False, repr=False)


@dataclass(frozen=True, slots=True)
class CheckWritten:
    """A check as a model wrote it. The worker contract decides whether it is usable."""

    check: Check
    model_id: str
    raw: RawAnswer | None = field(default=None, compare=False, repr=False)


@dataclass(frozen=True, slots=True)
class ProviderUnavailable:
    """The LLM provider gave no usable answer."""

    raw: RawAnswer | None = field(default=None, compare=False, repr=False)


@dataclass(frozen=True, slots=True)
class QuestionsReworded:
    """Questions as a model reworded them. The worker contract decides which are usable."""

    items: tuple[RewordedQuestion, ...]
    raw: RawAnswer | None = field(default=None, compare=False, repr=False)


@runtime_checkable
class LlmProvider(Protocol):
    async def check(
        self, request: AssessmentRequest, instructions: str, material: str
    ) -> CheckWritten | BrokenOutput | ProviderUnavailable:
        """Have a model check the reading session of the request.

        The instructions and the material are what the request is as text.
        """
        ...

    async def reword(
        self, instructions: str, material: str
    ) -> QuestionsReworded | BrokenOutput | ProviderUnavailable:
        """Have a model reword the questions in the material by the instructions.

        A provider without a rewording gives no answer, so the questions stand as
        they were written.
        """
        _ = instructions, material
        return ProviderUnavailable()


@dataclass(frozen=True, slots=True)
class PageRead:
    """One page as a model read it, with its printed number."""

    number: int | None
    text: str
    framing: str
    legibility: str


@dataclass(frozen=True, slots=True)
class PagesRead:
    """The pages as a model read them. The worker contract decides whether they are usable."""

    pages: Sequence[PageRead]
    model_id: str
    raw: RawAnswer | None = field(default=None, compare=False, repr=False)


@dataclass(frozen=True, slots=True)
class LookedAgain:
    """Whether a second look found each edge of a photo clear of the text of one page."""

    is_whole: bool
    raw: RawAnswer | None = field(default=None, compare=False, repr=False)


@runtime_checkable
class PageReader(Protocol):
    async def read_pages(
        self, content: bytes, media_type: str, language: str, broken: Sequence[str]
    ) -> PagesRead | BrokenOutput | ProviderUnavailable:
        """Have a model read the pages on a photo of a book in this language.

        `broken` names the rules that the answer before this one broke.
        """
        ...

    async def look_again(
        self, content: bytes, media_type: str, place: PagePlace
    ) -> LookedAgain | BrokenOutput | ProviderUnavailable:
        """Have a model say whether an edge of the photo cuts the text of the page at this place.

        A page reader without a second look gives no answer, so the framing that it
        read stands.
        """
        _ = content, media_type, place
        return ProviderUnavailable()


@dataclass(frozen=True, slots=True)
class BreakChecked:
    """Whether the text runs on from one page to another, as a model answered."""

    answer: Literal["runs_on", "does_not", "unclear"]
    model_id: str


@runtime_checkable
class PageBreakChecker(Protocol):
    async def check_break(
        self, instructions: str, material: str
    ) -> BreakChecked | BrokenOutput | ProviderUnavailable:
        """Have a model check the page break in the material by the instructions."""
        ...


@dataclass(frozen=True, slots=True)
class NotesWritten:
    """The notes as a model wrote them. The worker contract decides whether they are usable."""

    notes: StoryNotes
    model_id: str


@runtime_checkable
class NoteWriter(Protocol):
    async def write_notes(
        self, instructions: str, material: str
    ) -> NotesWritten | BrokenOutput | ProviderUnavailable:
        """Have a model write story notes on the material by the instructions."""
        ...


@dataclass(frozen=True, slots=True)
class Told:
    """A retelling as a model wrote it. The worker contract decides whether it is usable."""

    text: str
    model_id: str


@dataclass(frozen=True, slots=True)
class WordsFound:
    """The words that a model named. The worker contract decides which are usable."""

    words: tuple[str, ...]
    model_id: str
    raw: RawAnswer | None = field(default=None, compare=False, repr=False)


@runtime_checkable
class HardWordFinder(Protocol):
    async def find_words(
        self, instructions: str, material: str
    ) -> WordsFound | BrokenOutput | ProviderUnavailable:
        """Have a model name words of the material by the instructions."""
        ...


@runtime_checkable
class UnderlineFinder(Protocol):
    async def find_underlines(
        self, content: bytes, media_type: str
    ) -> WordsFound | BrokenOutput | ProviderUnavailable:
        """Have a model name the underlined words on a photo of pages."""
        ...


@runtime_checkable
class Reteller(Protocol):
    async def retell(
        self, instructions: str, material: str
    ) -> Told | BrokenOutput | ProviderUnavailable:
        """Have a model retell the material by the instructions."""
        ...


@dataclass(frozen=True, slots=True)
class Read:
    """What a model read of a book. Any part may be missing.

    The worker contract decides whether it is usable.
    """

    title: str | None
    author: str | None
    translator: str | None
    isbn: str | None
    language: str | None
    model_id: str


@runtime_checkable
class Recogniser(Protocol):
    async def read_photo(self, content: bytes, media_type: str) -> Read | ProviderUnavailable:
        """Have a model read the title, author, translator, ISBN and language off a photo."""
        ...

    async def read_text(self, text: str) -> Read | ProviderUnavailable:
        """Have a model split a search text into a title and an author, or read an ISBN."""
        ...
