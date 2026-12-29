"""The ports: what the use cases need from the world outside the core.

An adapter implements a port. A test wires a fake at the same port, and one
contract suite runs against both, so the fake behaves as the adapter does.

The ports are checkable at run time, so that the tests can verify the type of
every argument that is a port.
"""

from collections.abc import Mapping, Sequence
from collections.abc import Set as AbstractSet
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Literal, NewType, Protocol, runtime_checkable
from uuid import UUID

from dogear_domain.accounts import Account, AccountName, BirthDate, Theme, ThemePurchase, Tier
from dogear_domain.assessment import (
    Answer,
    Assessment,
    Explanation,
    Finding,
    Question,
    QuestionDraft,
    WordDraft,
)
from dogear_domain.books import (
    Book,
    Cover,
    Recognition,
    RecognitionRejection,
    Search,
    SearchText,
)
from dogear_domain.challenges import ChallengeAnswer, ChallengeOffer
from dogear_domain.identifiers import (
    AccountId,
    BookId,
    ChallengeId,
    ReadingSessionId,
    ScanId,
    UnknownWordId,
)
from dogear_domain.language import Language
from dogear_domain.photo import Photo, PhotoMediaType
from dogear_domain.reading import (
    AwaitingSummary,
    BreakAnswer,
    Completed,
    CompletedWithoutSummary,
    FinishedBook,
    HandedInReadingSession,
    NoteContent,
    PageBreak,
    PageText,
    Reading,
    ReadingSession,
    ReadPage,
    Retelling,
    Scan,
    StatedReadingTime,
    StoryNoteSet,
    SummaryText,
    UnfinishedReadingSession,
)
from dogear_domain.rejection import Rejected
from dogear_domain.skills import Skill
from dogear_domain.words import Asking, NamedWords, RecordedWord

PasswordHash = NewType("PasswordHash", str)
SignInToken = NewType("SignInToken", str)
TokenDigest = NewType("TokenDigest", bytes)
type AssessorRejection = Literal["assessor_unavailable"]
type RecogniserRejection = Literal["book_recognition_unavailable"]
type PageReaderRejection = Literal["page_reading_unavailable"]
type CatalogueRejection = Literal["book_catalogue_unavailable"]
type CoverRejection = Literal["book_cover_unknown", "book_catalogue_unavailable"]


@runtime_checkable
class Clock(Protocol):
    def now(self) -> datetime: ...


@runtime_checkable
class Identifiers(Protocol):
    def new(self) -> UUID: ...


@runtime_checkable
class Tokens(Protocol):
    def new(self) -> SignInToken:
        """Return a secret that cannot be guessed."""
        ...


@runtime_checkable
class PasswordHasher(Protocol):
    async def hash(self, password: str) -> PasswordHash: ...

    async def verify(self, password: str, password_hash: PasswordHash) -> bool: ...


@dataclass(frozen=True, slots=True)
class Credential:
    account: Account
    password_hash: PasswordHash


@runtime_checkable
class Accounts(Protocol):
    async def add(self, account: Account, password_hash: PasswordHash) -> bool:
        """Store the account. Return False when its name is taken, whatever the case."""
        ...

    async def credential_by_name(self, name: AccountName) -> Credential | None: ...

    async def record_sign_in(
        self, digest: TokenDigest, account: AccountId, expires_at: datetime
    ) -> None: ...

    async def account_by_sign_in(self, digest: TokenDigest, at: datetime) -> Account | None:
        """Return the account of a sign-in that has not ended at the moment ``at``."""
        ...

    async def end_sign_in(self, digest: TokenDigest) -> None: ...

    async def set_book_languages(self, account: AccountId, languages: tuple[Language, ...]) -> None:
        """Replace the book languages of the account, in the order given."""
        ...

    async def set_app_language(self, account: AccountId, language: Language | None) -> None:
        """Replace the app language of the account. None clears it."""
        ...

    async def set_tier(
        self, account: AccountId, birth_date: BirthDate | None, given_tier: Tier | None
    ) -> None:
        """Replace the birth date and the given tier of the account. None clears one."""
        ...

    async def set_goals(self, account: AccountId, goals: tuple[Skill, ...]) -> None:
        """Replace the goals of the account."""
        ...

    async def set_theme(self, account: AccountId, theme: Theme | None) -> None:
        """Replace the theme of the account. None clears it."""
        ...

    async def account(self, account: AccountId) -> Account | None: ...

    async def household(self) -> tuple[Account, ...]:
        """Every account, ordered by name."""
        ...


@dataclass(frozen=True, slots=True)
class Candidate:
    """A book that a catalogue knows and that matches a search.

    What the catalogue does not know is left out. The cover is an identifier
    that the catalogue gave: only the catalogue can turn it into a picture.
    """

    title: str
    author: str | None = None
    authors: tuple[str, ...] = ()
    language: Language | None = None
    page_count: int | None = None
    other_page_counts: tuple[int, ...] = ()
    cover_id: str | None = None
    translator: str | None = None
    publisher: str | None = None
    year: int | None = None


@dataclass(frozen=True, slots=True)
class CandidatePage:
    """One page of candidates, and whether the catalogue holds a next page."""

    candidates: Sequence[Candidate]
    more: bool


@runtime_checkable
class Catalogue(Protocol):
    """A source that recognises a book from what a person typed."""

    async def search(self, search: Search) -> CandidatePage | Rejected[CatalogueRejection]:
        """Return the page of candidates, the best match first. An outage is a rejection."""
        ...

    async def cover(self, cover_id: str) -> Cover | Rejected[CoverRejection]:
        """Return the cover that the catalogue gave the identifier."""
        ...


@runtime_checkable
class Recogniser(Protocol):
    """An LLM that reads the title, the author, the ISBN and the language of a book."""

    async def read_photo(
        self, photo: Photo
    ) -> Recognition | Rejected[RecogniserRejection | RecognitionRejection]:
        """Read a photo of a cover. An outage is a rejection."""
        ...

    async def read_text(
        self, text: SearchText
    ) -> Recognition | Rejected[RecogniserRejection | RecognitionRejection]:
        """Read the title and the author in a text that a person typed."""
        ...


@runtime_checkable
class Books(Protocol):
    async def add(
        self, book: Book, at: datetime, owner: AccountId, cover: Cover | None = None
    ) -> None:
        """Store the book of this account and its cover, if any, in the unit of work."""
        ...

    async def get(self, book_id: BookId) -> Book | None: ...

    async def list_all(self) -> Sequence[Book]:
        """Return every book in the order in which they were added.

        The answer holds no cover: a book says only whether it has one.
        """
        ...

    async def list_of(self, account: AccountId) -> Sequence[Book]:
        """Return the books of the account, as `list_all` does."""
        ...

    async def is_seen(self, book_id: BookId, account: AccountId, *, every_book: bool) -> bool:
        """Whether the book is stored and is one of the account, or the account sees every book."""
        ...

    async def owners(self) -> Mapping[BookId, AbstractSet[AccountId]]:
        """The accounts that each book belongs to. A book that nobody has is left out."""
        ...

    async def cover(self, book_id: BookId) -> Cover | None:
        """Return the cover of the book, or None when it has none or is unknown."""
        ...

    async def hold(self, book_id: BookId) -> None:
        """Hold the book until the unit of work ends: none starts to read or finishes it."""
        ...

    async def unlink(self, book_id: BookId, account: AccountId) -> None:
        """Take the book from the account. The book stays stored."""
        ...

    async def has_owner(self, book_id: BookId) -> bool: ...

    async def remove(self, book_id: BookId) -> None:
        """Delete the book, which no reading session or finish names, with its cover."""
        ...


@runtime_checkable
class ReadingSessions(Protocol):
    async def add(self, session: Reading) -> bool:
        """Store the start. Return False when the identifier is in use."""
        ...

    async def get(self, session_id: ReadingSessionId) -> ReadingSession | None:
        """Return the session for a transition and hold it until the unit of work ends.

        A second unit of work that asks for the same session waits, so two
        transitions of one session never interleave.
        """
        ...

    async def read(self, session_id: ReadingSessionId) -> ReadingSession | None:
        """Return the session without a hold, so a read waits for no transition."""
        ...

    async def record_stop(self, session: AwaitingSummary) -> None: ...

    async def record_timer(self, session: Reading | AwaitingSummary) -> None:
        """Store the stop and the pauses of the session, in place of those before."""
        ...

    async def record_summary(self, session: Completed) -> None:
        """Store the summary, and the stop and pauses, which the hand-in can end or merge."""
        ...

    async def record_completion(self, session: CompletedWithoutSummary) -> None:
        """Store that the session was handed in without a summary, with its stop and pauses."""
        ...

    async def unfinished(self, reader: AccountId) -> Sequence[UnfinishedReadingSession]:
        """Return the reader's sessions not handed in, in the order in which they started."""
        ...

    async def handed_in(self, reader: AccountId) -> Sequence[HandedInReadingSession]:
        """Return every handed-in session of the reader, in any order."""
        ...

    async def hold_of_book(self, book: BookId) -> Sequence[tuple[ReadingSessionId, AccountId]]:
        """Return each session of the book with its reader, and hold them as `get` does."""
        ...

    async def discard(self, session_id: ReadingSessionId) -> None:
        """Delete the session with everything that is stored about it, if it is stored.

        The identifier is remembered. A repeat changes nothing.
        """
        ...

    async def is_discarded(self, session_id: ReadingSessionId) -> bool: ...

    async def record_reading_time(self, stated: StatedReadingTime) -> None:
        """Store the time that a reader states for a reading session, in place of an earlier one."""
        ...

    async def reading_times(
        self, sessions: Sequence[ReadingSessionId]
    ) -> Sequence[StatedReadingTime]:
        """Return the stated times of these reading sessions, in any order."""
        ...


@dataclass(frozen=True, slots=True)
class PendingAssessment:
    session: ReadingSessionId
    # The app language of the device that told that the pages are complete, once one did.
    language: Language | None
    attempts: int


@runtime_checkable
class Assessments(Protocol):
    async def enqueue(self, session: ReadingSessionId, due: datetime) -> None:
        """Make the assessment of a stored reading session pending from the moment ``due``."""
        ...

    async def release(self, session: ReadingSessionId, language: Language, at: datetime) -> None:
        """Store the language of a pending assessment and make it due at ``at``.

        One that was attempted keeps its wait. A repeat changes nothing else.
        """
        ...

    async def retry_now(self, pending: PendingAssessment, at: datetime) -> None:
        """Make the assessment due at ``at``. The attempt that it was claimed for does not count."""
        ...

    async def claim(self, at: datetime) -> PendingAssessment | None:
        """Return one assessment that is due and hold it until the unit of work ends.

        A second unit of work skips an assessment that is held.
        """
        ...

    async def postpone(self, pending: PendingAssessment, until: datetime) -> None:
        """Count one more attempt and make the assessment due at ``until``."""
        ...

    async def record(self, assessment: Assessment) -> None:
        """Store the assessment, unless its reading session has one.

        The reading session has no pending assessment afterwards. The explanations are read
        through `UnknownWords`, so an assessment that is read back holds none.
        """
        ...

    async def remove(self, session: ReadingSessionId) -> None:
        """End the pending assessment of a reading session without one."""
        ...

    async def pending_of(self, session: ReadingSessionId) -> PendingAssessment | None:
        """The pending assessment of a reading session, without holding it."""
        ...

    async def pending_of_sessions(
        self, sessions: Sequence[ReadingSessionId]
    ) -> Mapping[ReadingSessionId, PendingAssessment]:
        """The pending assessments of those reading sessions that have one, without holding them."""
        ...

    async def of_session(self, session: ReadingSessionId) -> Assessment | None: ...

    async def of_sessions(
        self, sessions: Sequence[ReadingSessionId]
    ) -> Mapping[ReadingSessionId, Assessment]:
        """The assessments of those reading sessions that have one."""
        ...

    async def add_answer(self, answer: Answer) -> None:
        """Store the answer to a stored question. The first one of a question is kept."""
        ...

    async def answers(self, session: ReadingSessionId) -> Sequence[Answer]:
        """Return the answers to the questions of a reading session."""
        ...

    async def answers_of_sessions(
        self, sessions: Sequence[ReadingSessionId]
    ) -> Mapping[ReadingSessionId, Sequence[Answer]]:
        """The answers of those reading sessions that have one, each in the order of `answers`."""
        ...


@dataclass(frozen=True, slots=True)
class ReadPages:
    """The pages that a model read on a photo, before the checks."""

    pages: Sequence[ReadPage]
    model: str


@runtime_checkable
class PageReader(Protocol):
    """A model that reads the pages of a book on a photo."""

    async def read(
        self, photo: Photo, language: Language
    ) -> ReadPages | Rejected[PageReaderRejection]:
        """Read the pages of a photo of a book in this language. An outage is a rejection."""
        ...


@runtime_checkable
class Pages(Protocol):
    async def add(self, scan: Scan) -> bool:
        """Store the scan and its pages. Return False when the identifier is in use."""
        ...

    async def scan(self, scan_id: ScanId) -> Scan | None: ...

    async def clear(self, scan_id: ScanId) -> None:
        """Remove the pages of the scan and keep the scan, so it still counts."""
        ...

    async def hand_in(self, session_id: ReadingSessionId, at: datetime) -> None:
        """Record the moment for each scan of the reading session that has none."""
        ...

    async def count(self, session_id: ReadingSessionId) -> int:
        """Return the number of scans of a reading session."""
        ...

    async def history(self, reader: AccountId, book: BookId) -> Sequence[Scan]:
        """Return every scan that the reader made of the book."""
        ...

    async def finishes(self, reader: AccountId, book: BookId) -> Sequence[datetime]:
        """Return the moments at which the reader finished the book."""
        ...

    async def all_finishes(self, reader: AccountId) -> Sequence[FinishedBook]:
        """Return every time that the reader finished a book."""
        ...

    async def of_sessions(self, sessions: Sequence[ReadingSessionId]) -> Sequence[Scan]:
        """Return every scan of these reading sessions."""
        ...

    async def finish(self, finished: FinishedBook) -> None:
        """Record that the reader finished the book. A repeat changes nothing."""
        ...

    async def remove_finishes(self, book: BookId, reader: AccountId | None) -> None:
        """Delete the finishes of the book by this reader, or by every reader for None."""
        ...


type PageBreakRejection = Literal["page_break_checker_unavailable"]


@dataclass(frozen=True, slots=True)
class CheckedBreak:
    """Whether the text runs on from one page to another, as a model answered."""

    answer: BreakAnswer
    model: str
    instructions: str


@runtime_checkable
class PageBreakChecker(Protocol):
    async def check(
        self, language: Language, first: PageText, second: PageText
    ) -> CheckedBreak | Rejected[PageBreakRejection]:
        """Have a model tell whether the text runs on. An outage is a rejection."""
        ...


@runtime_checkable
class PageBreaks(Protocol):
    async def add(self, session: ReadingSessionId, checked: PageBreak) -> bool:
        """Store the answer. Return False, and keep the first, when these pages have one."""
        ...

    async def of_session(self, session: ReadingSessionId) -> Sequence[PageBreak]:
        """Return every answer of a reading session."""
        ...

    async def of_sessions(
        self, sessions: Sequence[ReadingSessionId]
    ) -> Mapping[ReadingSessionId, Sequence[PageBreak]]:
        """Return the answers of these reading sessions, for each that has one."""
        ...


type StoryWriterRejection = Literal["story_note_writer_unavailable"]

# The wait after a change of the photos, so that the photos of one sitting are written once.
STORY_NOTE_WAIT = timedelta(seconds=5)
# How long after the hand-in the pages count as complete, where no device says so.
WAIT_FOR_PAGES = timedelta(hours=24)


@dataclass(frozen=True, slots=True)
class StoryRequest:
    """What the story notes of a passage are written from. It names nobody."""

    language: Language
    # The text of the passage. Pages are absent between two parts.
    parts: Sequence[str]
    # The notes of each reading session before this one, the earliest first.
    earlier: Sequence[Sequence[NoteContent]]
    absent_before: bool


@dataclass(frozen=True, slots=True)
class WrittenNotes:
    """The answer of the writer, before the quotes are checked."""

    notes: Sequence[NoteContent]
    model: str
    instructions: str


@runtime_checkable
class StoryNoteWriter(Protocol):
    async def write(self, request: StoryRequest) -> WrittenNotes | Rejected[StoryWriterRejection]:
        """Have a model write the story notes of a passage. An outage is a rejection."""
        ...


@dataclass(frozen=True, slots=True)
class PendingStoryNotes:
    session: ReadingSessionId
    # A new one for each change of the photos.
    change: UUID
    attempts: int


@runtime_checkable
class StoryNotes(Protocol):
    async def mark(self, session: ReadingSessionId, change: UUID, due: datetime) -> None:
        """Make the story notes of a stored reading session pending, with no attempt made."""
        ...

    async def claim(self, at: datetime) -> PendingStoryNotes | None:
        """Return pending notes that are due and hold them until the unit of work ends.

        A second unit of work skips notes that are held.
        """
        ...

    async def postpone(self, pending: PendingStoryNotes, until: datetime) -> None:
        """Count one more attempt and make the notes due at ``until``."""
        ...

    async def record(
        self, pending: PendingStoryNotes, notes: StoryNoteSet, *, is_done: bool
    ) -> bool:
        """Replace the notes of the reading session, and end the pending work when done.

        Return False, and store nothing, when the photos have changed since the claim.
        """
        ...

    async def remove(self, pending: PendingStoryNotes) -> bool:
        """Remove the notes and the pending work, unless the photos have changed since."""
        ...

    async def of_book(self, reader: AccountId, book: BookId) -> Sequence[StoryNoteSet]:
        """Return the notes of every reading session of the reader and the book."""
        ...

    async def settled(self, session: ReadingSessionId) -> StoryNoteSet | Literal["pending"] | None:
        """Return the notes of the reading session, "pending" while they are, or None."""
        ...

    async def retellable(
        self, sessions: Sequence[ReadingSessionId]
    ) -> AbstractSet[ReadingSessionId]:
        """Return those of these reading sessions whose notes are pending or hold a quoted
        event or character."""
        ...


type DictionaryRejection = Literal["dictionary_unavailable"]


@dataclass(frozen=True, slots=True)
class DictionaryEntry:
    """What a dictionary says of one word in one language."""

    # The meanings that it lists, in its own notation.
    text: str = field(repr=False)
    # The permanent addresses of the pages that the text comes from.
    sources: tuple[str, ...]


@runtime_checkable
class Dictionary(Protocol):
    """A source outside the instance that says what a word can mean."""

    @property
    def name(self) -> str:
        """Which dictionary this is, with the version of how it reads a page."""
        ...

    @property
    def languages(self) -> frozenset[Language]: ...

    async def look_up(
        self, language: Language, words: Sequence[str]
    ) -> Mapping[str, DictionaryEntry] | Rejected[DictionaryRejection]:
        """Look words of one of its languages up. A word that the mapping lacks is not in the
        dictionary. An outage is a rejection."""
        ...


@dataclass(frozen=True, slots=True)
class LookedUp:
    """One word that a dictionary answered about."""

    word: str
    # None: the dictionary does not hold it.
    entry: DictionaryEntry | None


@runtime_checkable
class DictionaryEntries(Protocol):
    """The stored answers of dictionaries. An answer names no reader and no reading session."""

    async def of(
        self, dictionary: str, language: Language, words: Sequence[str], since: datetime
    ) -> Mapping[str, DictionaryEntry | None]:
        """The answers about these words that were looked up after ``since``.

        None says that the dictionary does not hold the word.
        """
        ...

    async def store(
        self,
        dictionary: str,
        language: Language,
        answers: Mapping[str, DictionaryEntry | None],
        at: datetime,
    ) -> None:
        """Store the answers, each in place of an older one of the same word."""
        ...

    async def forget_before(self, moment: datetime) -> None:
        """Delete the answers of every dictionary that were looked up up to and including
        the moment."""
        ...

    async def forget_all(self) -> None: ...


@dataclass(frozen=True, slots=True)
class AssessmentRequest:
    """What a reading session is assessed from. It names nobody."""

    story: StoryRequest
    summary: SummaryText | None
    # The language that the reader reads the findings and the questions in.
    own: Language
    # The ages of the tier of the reader, and nothing else of them.
    youngest: int
    oldest: int | None
    # The number of questions of each kind to write.
    basic_questions: int
    inferential_questions: int
    # The unknown words that the passage holds, each to explain and to ask about.
    words: Sequence[str] = ()
    # The unknown words that it does not hold, each to explain in general and to ask about.
    general_words: Sequence[str] = ()
    # What a dictionary says of some of both: the word as it is asked, and the text.
    dictionary: Sequence[tuple[str, str]] = ()


@dataclass(frozen=True, slots=True)
class Judgement:
    """The answer of the assessment worker, before the domain has checked it."""

    findings: Sequence[Finding]
    questions: Sequence[QuestionDraft]
    model: str
    rubric: str
    words: Sequence[WordDraft] = ()
    # Of the general words. The quote of such a draft is empty.
    general_words: Sequence[WordDraft] = ()


@runtime_checkable
class Assessor(Protocol):
    async def assess(self, request: AssessmentRequest) -> Judgement | Rejected[AssessorRejection]:
        """Have a model check a reading session. An outage is a rejection."""
        ...


type RetellerRejection = Literal["retelling_unavailable"]


# The youngest and the oldest age of a tier. The highest tier has no oldest one.
type Ages = tuple[int, int | None]


@runtime_checkable
class Reteller(Protocol):
    async def retell(
        self, language: Language, notes: Sequence[NoteContent], ages: Ages | None = None
    ) -> Retelling | Rejected[RetellerRejection]:
        """Have a model retell the notes in this language, for a reader of these ages.

        Without ages, nothing is told of the reader. An outage is a rejection.
        """
        ...


@runtime_checkable
class Retellings(Protocol):
    """Removing or replacing the story notes of a reading session removes its retellings."""

    async def add(self, session: ReadingSessionId, retelling: Retelling) -> None:
        """Store the retelling of a reading session that has notes.

        The first one of a session and a language is kept.
        """
        ...

    async def of(self, session: ReadingSessionId, language: Language) -> Retelling | None: ...


type HardWordRejection = Literal["hard_words_unavailable"]


@runtime_checkable
class HardWordFinder(Protocol):
    async def find(
        self, language: Language, parts: Sequence[str], youngest: int, oldest: int | None
    ) -> Sequence[str] | Rejected[HardWordRejection]:
        """Have a model name the words of a passage that are hard at these ages.

        The hardest first. An outage is a rejection.
        """
        ...


type UnderlineRejection = Literal["underlines_unavailable"]


@runtime_checkable
class UnderlineFinder(Protocol):
    async def find(self, photo: Photo) -> Sequence[str] | Rejected[UnderlineRejection]:
        """Have a model name the words on a photo that have a line under them."""
        ...


@dataclass(frozen=True, slots=True)
class RawAnswer:
    """What a model returned to one request, before the assessment worker checked it."""

    text: str = field(repr=False)
    stop_reason: str
    model: str
    instructions: str


type RawAnswerKind = Literal["page_reading", "underlines", "assessment"]


@dataclass(frozen=True, slots=True)
class WithRawAnswers[Answer]:
    """An answer, with the raw answer of each attempt that a model answered."""

    answer: Answer
    raw_answers: Sequence[RawAnswer] = ()


@runtime_checkable
class RawAnswerModels(Protocol):
    """The page reader, the underline finder and the assessor with their raw answers."""

    async def read_pages(
        self, photo: Photo, language: Language
    ) -> WithRawAnswers[ReadPages | Rejected[PageReaderRejection]]: ...

    async def find_underlines(
        self, photo: Photo
    ) -> WithRawAnswers[Sequence[str] | Rejected[UnderlineRejection]]: ...

    async def assess(
        self, request: AssessmentRequest
    ) -> WithRawAnswers[Judgement | Rejected[AssessorRejection]]: ...


@dataclass(frozen=True, slots=True)
class KeptPhoto:
    """A photo of pages that is kept for the retention period."""

    scan: ScanId
    session: ReadingSessionId
    photo: Photo = field(repr=False)
    kept_at: datetime


@dataclass(frozen=True, slots=True)
class ListedPhoto:
    """A kept photo without its content."""

    scan: ScanId
    media_type: PhotoMediaType
    kept_at: datetime


@dataclass(frozen=True, slots=True)
class ToldToModel:
    """What an assessment request held that the core server does not store."""

    own: Language
    youngest: int
    oldest: int | None
    # What the dictionary answered about the words. None where no lookup was made. A word
    # that was to be looked up and is absent got no answer.
    dictionary: tuple[LookedUp, ...] | None = None


@dataclass(frozen=True, slots=True)
class KeptAnswer:
    id: UUID
    session: ReadingSessionId
    # The photo that the answer is about. An answer about an assessment has none.
    scan: ScanId | None
    kind: RawAnswerKind
    raw: RawAnswer
    kept_at: datetime
    # Only with an answer about an assessment.
    told: ToldToModel | None = None


@dataclass(frozen=True, slots=True)
class KeptOfSession:
    """What is kept of one reading session, each in the order of its moments."""

    photos: Sequence[ListedPhoto]
    answers: Sequence[KeptAnswer]


@dataclass(frozen=True, slots=True)
class Forgotten:
    """How many photos and raw answers a deletion removed."""

    photos: int
    answers: int


@runtime_checkable
class KeptRecords(Protocol):
    """The kept photos and raw answers. Discarding a reading session deletes its own."""

    async def add_photo(self, photo: KeptPhoto) -> None:
        """Keep the photo of a stored reading session. A repeat changes nothing."""
        ...

    async def add_answers(self, answers: Sequence[KeptAnswer]) -> None:
        """Keep the answers. One about a photo that is not kept is not stored."""
        ...

    async def forget_photo(self, session: ReadingSessionId, scan: ScanId) -> None:
        """Delete the photo, where it is of this session, and its answers.

        The answers of the session about an assessment go too.
        """
        ...

    async def forget_before(self, moment: datetime) -> Forgotten:
        """Delete all that was kept up to and including the moment.

        An answer about a photo goes with its photo.
        """
        ...

    async def forget_all(self) -> Forgotten: ...

    async def sessions(self) -> Sequence[ReadingSessionId]:
        """The reading sessions of which something is kept."""
        ...

    async def of_session(self, session: ReadingSessionId) -> KeptOfSession: ...

    async def photo(self, scan: ScanId) -> KeptPhoto | None:
        """One kept photo with its content."""
        ...


@dataclass(frozen=True, slots=True)
class AskedWord:
    """What is stored about the word that a word question asks about."""

    word: UnknownWordId
    text: str
    # The reading session in which the word was named, and its book.
    session: ReadingSessionId
    book: BookId
    explanation: str | None


@runtime_checkable
class UnknownWords(Protocol):
    """Deleting a reading session deletes its words and their explanations."""

    async def add(self, named: NamedWords) -> None:
        """Store that the reader of a stored reading session looked for words, and which."""
        ...

    async def of_sessions(
        self, sessions: Sequence[ReadingSessionId]
    ) -> Mapping[ReadingSessionId, NamedWords]:
        """The words of those reading sessions in which the reader looked for them."""
        ...

    async def of_reader(self, reader: AccountId) -> Sequence[RecordedWord]:
        """Every word of the reader, by the moment of naming, then as it was handed in."""
        ...

    async def askings(self, reader: AccountId) -> Sequence[Asking]:
        """Every word question on the reading sessions of the reader, in any order."""
        ...

    async def explanations(
        self, words: Sequence[UnknownWordId]
    ) -> Mapping[UnknownWordId, Explanation]:
        """The explanations of those words that have one."""
        ...

    async def questions_of(
        self, words: Sequence[UnknownWordId]
    ) -> Mapping[UnknownWordId, Question]:
        """For each word that has one, the word question of its own reading session."""
        ...

    async def asked_in(self, session: ReadingSessionId) -> Mapping[UnknownWordId, AskedWord]:
        """The words that the word questions of a reading session ask about, if stored."""
        ...

    async def named(self, words: Sequence[UnknownWordId]) -> Mapping[UnknownWordId, AskedWord]:
        """Those of these words that are stored, with what is stored about each."""
        ...


@dataclass(frozen=True, slots=True)
class StoredChallenge:
    """An offer with its answers, in the order of their moments."""

    offer: ChallengeOffer
    answers: Sequence[ChallengeAnswer] = ()


@dataclass(frozen=True, slots=True)
class ChallengeQuestion:
    question: Question
    # None while the reader has not answered it.
    answer: Answer | None = None


@runtime_checkable
class Challenges(Protocol):
    """The offers of challenges, their questions, and what a reader answered."""

    async def add(self, offer: ChallengeOffer, questions: Sequence[Question]) -> bool:
        """Store the offer and its questions, in their order.

        Return False, and store nothing, when the account has an offer of that day.
        """
        ...

    async def newest(self, account: AccountId) -> StoredChallenge | None:
        """The offer that was made to the account last."""
        ...

    async def of_reader(self, account: AccountId) -> Sequence[StoredChallenge]:
        """Every offer to the account, the earliest first."""
        ...

    async def get(self, challenge: ChallengeId) -> StoredChallenge | None:
        """Return the challenge for an answer and hold it until the unit of work ends.

        A second unit of work that asks for the same one waits, so two answers of
        one challenge never interleave.
        """
        ...

    async def questions_of(
        self, challenges: Sequence[ChallengeId]
    ) -> Mapping[ChallengeId, Sequence[ChallengeQuestion]]:
        """The questions of those challenges that have any, in their order."""
        ...

    async def add_answer(self, challenge: ChallengeId, answer: ChallengeAnswer) -> None:
        """Store what the reader answered to a stored offer."""
        ...

    async def add_question_answer(self, answer: Answer) -> None:
        """Store the answer to a stored question of a challenge. The first one is kept."""
        ...


@runtime_checkable
class Purchases(Protocol):
    """The themes that accounts bought."""

    async def of_account(self, account: AccountId) -> Sequence[ThemePurchase]:
        """The purchases of the account, in the order of their moments."""
        ...

    async def hold(self, account: AccountId) -> None:
        """Hold the purchases of a stored account until the unit of work ends.

        A second unit of work that asks for the same one waits, so two purchases of
        one account never interleave.
        """
        ...

    async def add(self, purchase: ThemePurchase) -> None:
        """Store the purchase. One of a theme that the account bought already is a fault."""
        ...


@runtime_checkable
class UnitOfWork(Protocol):
    @property
    def accounts(self) -> Accounts: ...

    @property
    def books(self) -> Books: ...

    @property
    def reading_sessions(self) -> ReadingSessions: ...

    @property
    def assessments(self) -> Assessments: ...

    @property
    def pages(self) -> Pages: ...

    @property
    def page_breaks(self) -> PageBreaks: ...

    @property
    def story_notes(self) -> StoryNotes: ...

    @property
    def retellings(self) -> Retellings: ...

    @property
    def unknown_words(self) -> UnknownWords: ...

    @property
    def dictionary_entries(self) -> DictionaryEntries: ...

    @property
    def challenges(self) -> Challenges: ...

    @property
    def purchases(self) -> Purchases: ...

    @property
    def kept(self) -> KeptRecords: ...


@runtime_checkable
class Database(Protocol):
    def begin(self) -> AbstractAsyncContextManager[UnitOfWork]:
        """Open a unit of work: stored as a whole on a normal exit, not at all on an error."""
        ...

    async def reachable(self) -> bool:
        """Whether the database answers now. An outage is False and no exception."""
        ...
