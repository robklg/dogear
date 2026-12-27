"""Reading sessions and the summaries that complete them.

A reading session has three states, ``Reading``, then ``AwaitingSummary``,
then completed, which is ``Completed`` with a summary or
``CompletedWithoutSummary``. A transition returns the next state and leaves
its input unchanged.

The device of the reader records each moment and sends it, repeatedly when
an answer is lost. A transition therefore takes the moment as ``at``, refuses
a moment that is out of order, and returns the recorded state for a repeat.

A reader who has stopped photographs the pages they read. A scan is one
photo: the pages that a model read on it, never the photo.
"""

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta
from hashlib import sha256
from typing import Literal, NewType, assert_never
from unicodedata import normalize

from dogear_domain.identifiers import AccountId, BookId, ReadingSessionId, ScanId, SummaryId
from dogear_domain.language import Language
from dogear_domain.rejection import Rejected
from dogear_domain.skills import Skill, goals_of

SUMMARY_MAX_LENGTH = 4000
SCAN_LIMIT = 60
PAGE_TEXT_MAX_LENGTH = 10_000
PAGE_NUMBER_MAX = 100_000
# A word that a line break divides: "hun-\ngry".
HYPHENATION = re.compile(r"(?<=\w)-\n\s*(?=\w)")
# The same word divided by a page break.
DIVIDED_AT_END = re.compile(r"(?<=\w)-$")
# An en dash or an em dash.
DASH = re.compile("[\u2013\u2014]")

type Framing = Literal["whole", "partial", "clipped"]
type Legibility = Literal["clear", "partly", "poor"]
FRAMINGS: tuple[Framing, ...] = ("whole", "partial", "clipped")
LEGIBILITIES: tuple[Legibility, ...] = ("clear", "partly", "poor")
type BreakAnswer = Literal["runs_on", "does_not", "unclear"]
BREAK_ANSWERS: tuple[BreakAnswer, ...] = ("runs_on", "does_not", "unclear")

PageText = NewType("PageText", str)
# Tells apart two pages without a number, also where the text is absent.
PageDigest = NewType("PageDigest", str)
type ScanRejection = Literal["reading_session_not_stopped", "scans_too_many"]
type PageRejection = Literal["page_not_recognised"]
type DiscardRejection = Literal["reading_session_completed"]

SummaryText = NewType("SummaryText", str)
type StopRejection = Literal["reading_session_not_reading", "reading_session_stopped_before_start"]
type SummaryTextRejection = Literal["summary_blank", "summary_too_long"]
type CompletionRejection = Literal[
    "reading_session_not_awaiting_summary", "reading_session_completed_before_stop"
]
type SummaryRejection = (
    Literal["reading_session_not_awaiting_summary", "summary_written_before_stop"]
    | SummaryTextRejection
)
type ReadingTimeRejection = Literal["reading_session_not_completed", "reading_time_too_long"]


@dataclass(frozen=True, slots=True)
class Summary:
    id: SummaryId
    text: SummaryText
    written_at: datetime


@dataclass(frozen=True, slots=True)
class Reading:
    id: ReadingSessionId
    reader: AccountId
    book: BookId
    started_at: datetime
    # The goals in effect at the start, in every state.
    goals: tuple[Skill, ...] = ()
    # The date of the start where the reader was, in every state. None from before days were kept.
    day: date | None = None


@dataclass(frozen=True, slots=True)
class AwaitingSummary:
    id: ReadingSessionId
    reader: AccountId
    book: BookId
    started_at: datetime
    stopped_at: datetime
    goals: tuple[Skill, ...] = ()
    day: date | None = None


@dataclass(frozen=True, slots=True)
class Completed:
    id: ReadingSessionId
    reader: AccountId
    book: BookId
    started_at: datetime
    stopped_at: datetime
    summary: Summary
    goals: tuple[Skill, ...] = ()
    day: date | None = None


@dataclass(frozen=True, slots=True)
class CompletedWithoutSummary:
    id: ReadingSessionId
    reader: AccountId
    book: BookId
    started_at: datetime
    stopped_at: datetime
    completed_at: datetime
    goals: tuple[Skill, ...] = ()
    day: date | None = None


type UnfinishedReadingSession = Reading | AwaitingSummary
# A completed reading session is one that was handed in.
type HandedInReadingSession = Completed | CompletedWithoutSummary
type ReadingSession = UnfinishedReadingSession | HandedInReadingSession


@dataclass(frozen=True, slots=True)
class StatedReadingTime:
    """How long a reader says they read in a reading session, in whole minutes."""

    session: ReadingSessionId
    minutes: int
    stated_at: datetime


@dataclass(frozen=True, slots=True)
class ReadPage:
    """One page as a model answered it, before the checks."""

    number: int | None
    text: str
    framing: Framing
    legibility: Legibility


@dataclass(frozen=True, slots=True)
class Page:
    """One page as a model read it. A picture or a blank page has no words and an empty text.

    An earlier version removed the text of some pages, and stored no framing and no legibility.
    """

    number: int | None
    words: int
    digest: PageDigest
    text: PageText | None
    framing: Framing | None
    legibility: Legibility | None


@dataclass(frozen=True, slots=True)
class Scan:
    """What was read on one photo of a reading session, and by which model."""

    id: ScanId
    session: ReadingSessionId
    # The stop of the reading session, which places the scan before or after a finished book.
    stopped_at: datetime
    # Since when the core server holds both the scan and the summary of its reading session, or None
    # while it lacks the summary. By its own clock: a device can hand in long after it wrote.
    handed_in_at: datetime | None
    # When the device took the photo: answers arrive in any order.
    taken_at: datetime
    model: str
    pages: Sequence[Page]
    # The photo that this one was taken in place of. It may be unknown, or of another session.
    retake_of: ScanId | None = None
    # The words of these pages that a model saw a line under.
    underlined: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class PageBreak:
    """Whether the text runs on from the end of one page to the start of another, by a model."""

    first: PageDigest
    second: PageDigest
    answer: BreakAnswer
    model: str
    instructions: str


@dataclass(frozen=True, slots=True)
class FinishedBook:
    """A reader read a book to the end."""

    reader: AccountId
    book: BookId
    finished_at: datetime


def count_words(text: str) -> int:
    """The runs between spaces that hold a letter or a digit. A divided word counts once."""
    joined = HYPHENATION.sub("", text)
    return sum(1 for run in joined.split() if any(letter.isalnum() for letter in run))


def text_words(text: str) -> Sequence[str]:
    """The words of a text in order. Case, punctuation and line breaks do not change them."""
    joined = HYPHENATION.sub("", normalize("NFC", text))
    return [
        word
        for run in joined.split()
        if (word := "".join(letter for letter in run.casefold() if letter.isalnum()))
    ]


def word_runs(text: str) -> frozenset[str]:
    """The runs of three words of a text."""
    words = text_words(text)
    return frozenset(" ".join(words[start : start + 3]) for start in range(len(words) - 2))


@dataclass(frozen=True, slots=True)
class EventNote:
    """What happened, and why where the text tells it."""

    what: str
    why: str
    quote: str


@dataclass(frozen=True, slots=True)
class CharacterNote:
    """Who a character is, and what they want or feel."""

    who: str
    what: str
    quote: str


@dataclass(frozen=True, slots=True)
class OpenQuestionNote:
    """What a reader wonders and the text has not answered yet."""

    question: str
    quote: str


type NoteContent = EventNote | CharacterNote | OpenQuestionNote


@dataclass(frozen=True, slots=True)
class StoryNote:
    """One note as a model wrote it, and whether its quote is in the passage.

    A note without its quote is kept, to inspect the model, and used nowhere.
    """

    content: NoteContent
    quoted: bool
    # The number of the page where the quote starts, if the page has one.
    page: int | None


@dataclass(frozen=True, slots=True)
class StoryNoteSet:
    """The story notes of one reading session, as one answer of a model."""

    session: ReadingSessionId
    model: str
    instructions: str
    notes: Sequence[StoryNote]


RETELLING_MAX_LENGTH = 1000


@dataclass(frozen=True, slots=True)
class Retelling:
    """What happened in one reading session, in one app language, as a model wrote it.

    The text has 1 to ``RETELLING_MAX_LENGTH`` characters.
    """

    language: Language
    text: str
    model: str
    instructions: str


type Words = list[tuple[str, int | None]]


def words_of(pages: Sequence[Page]) -> Words:
    """The words of pages that follow each other, each with the number of its page.

    A word that a page break divides is one word, of the page where it starts.
    """
    words: Words = []
    divided = False
    for page in pages:
        text = page.text or ""
        found = [(word, page.number) for word in quoted_words(text)]
        if divided and found and words:
            (start, number), (end, _) = words[-1], found.pop(0)
            words[-1] = (start + end, number)
        words.extend(found)
        divided = DIVIDED_AT_END.search(text.rstrip()) is not None
    return words


def quoted_words(text: str) -> Sequence[str]:
    """The words of a text as a quote is compared: a dash separates two words."""
    return text_words(DASH.sub(" ", text))


def word_key(text: str) -> str:
    """What tells two words apart: their letters, without case and punctuation."""
    return " ".join(quoted_words(text))


def holds(quote: str, text: str) -> bool:
    """Whether the words of the text follow each other in the quote."""
    return quote_start(text, [[(word, None) for word in quoted_words(quote)]])[0]


def quote_start(quote: str, parts: Sequence[Words]) -> tuple[bool, int | None]:
    """Whether a part holds the quote, and the number of the page where the quote starts.

    Whole words are compared, so case, spacing and punctuation change nothing.
    """
    wanted = quoted_words(quote)
    if not wanted:
        return False, None
    for part in parts:
        texts = [word for word, _ in part]
        for start in range(len(texts) - len(wanted) + 1):
            if texts[start : start + len(wanted)] == wanted:
                return True, part[start][1]
    return False, None


def place_notes(
    contents: Sequence[NoteContent], parts: Sequence[Sequence[Page]]
) -> Sequence[StoryNote]:
    """The notes of an answer against the passage, given as the parts between absent pages."""
    words = [words_of(part) for part in parts]
    return [StoryNote(content, *quote_start(content.quote, words)) for content in contents]


def is_usable(notes: Sequence[StoryNote]) -> bool:
    """An answer that has notes, none of which is quoted, says nothing about the passage."""
    return not notes or any(note.quoted for note in notes)


def not_in_passage(
    notes: Sequence[StoryNote], parts: Sequence[Sequence[Page]]
) -> Sequence[StoryNote]:
    """The quoted notes of an earlier reading session that this passage does not hold.

    A reader reads pages again. A note of such a page or quote would tell the
    model not to note it, and the notes of this passage would lack it.
    """
    words = [words_of(part) for part in parts]
    numbers = {page.number for part in parts for page in part if page.number is not None}
    return [
        note
        for note in notes
        if note.quoted
        and note.page not in numbers
        and not quote_start(note.content.quote, words)[0]
    ]


def may_discard(session: ReadingSession) -> UnfinishedReadingSession | Rejected[DiscardRejection]:
    match session:
        case Reading() | AwaitingSummary():
            return session
        case Completed() | CompletedWithoutSummary():
            return Rejected("reading_session_completed")
        case _:
            assert_never(session)


def state_reading_time(
    session: ReadingSession, minutes: int, at: datetime
) -> StatedReadingTime | Rejected[ReadingTimeRejection]:
    """A reader can state less than the timer ran, and no more. A new time replaces the old one."""
    if minutes < 1:
        raise ValueError("a stated reading time is at least a minute")
    match session:
        case Reading() | AwaitingSummary():
            return Rejected("reading_session_not_completed")
        case Completed() | CompletedWithoutSummary():
            # By UTC: two moments of one time zone subtract as the clock on the wall shows them.
            timer = session.stopped_at.astimezone(UTC) - session.started_at.astimezone(UTC)
            if minutes > timer // timedelta(minutes=1):
                return Rejected("reading_time_too_long")
            return StatedReadingTime(session.id, minutes, at)
        case _:
            assert_never(session)


def may_scan(
    session: ReadingSession, scans_so_far: int
) -> AwaitingSummary | HandedInReadingSession | Rejected[ScanRejection]:
    match session:
        case Reading():
            return Rejected("reading_session_not_stopped")
        case AwaitingSummary() | Completed() | CompletedWithoutSummary():
            if scans_so_far >= SCAN_LIMIT:
                return Rejected("scans_too_many")
            return session
        case _:
            assert_never(session)


def framing_named(name: str) -> Framing | None:
    return next((framing for framing in FRAMINGS if framing == name), None)


def legibility_named(name: str) -> Legibility | None:
    return next((legibility for legibility in LEGIBILITIES if legibility == name), None)


def break_answer_named(name: str) -> BreakAnswer | None:
    return next((answer for answer in BREAK_ANSWERS if answer == name), None)


def new_page(read: ReadPage) -> Page | None:
    """The page, or None when its words are unseen or its text is longer than a page can be."""
    stripped = read.text.strip()
    words = count_words(stripped)
    if len(stripped) > PAGE_TEXT_MAX_LENGTH:
        return None
    if not words:
        # A picture or a blank page, unless the photo hides the words.
        if read.framing != "whole" or read.legibility != "clear":
            return None
        stripped = ""
    number = read.number
    printed = number if number is not None and 0 < number <= PAGE_NUMBER_MAX else None
    return Page(
        number=printed,
        words=words,
        digest=PageDigest(sha256(" ".join(stripped.split()).encode()).hexdigest()),
        text=PageText(stripped),
        framing=read.framing,
        legibility=read.legibility,
    )


def new_scan(
    scan_id: ScanId,
    session: AwaitingSummary | HandedInReadingSession,
    read: Sequence[ReadPage],
    model: str,
    taken_at: datetime,
) -> Scan | Rejected[PageRejection]:
    """The scan of the pages that a model read, before it is handed in."""
    pages = tuple(page for each in read if (page := new_page(each)) is not None)
    if not pages:
        return Rejected("page_not_recognised")
    return Scan(
        id=scan_id,
        session=session.id,
        stopped_at=session.stopped_at,
        handed_in_at=None,
        taken_at=taken_at,
        model=model,
        pages=pages,
    )


def parse_summary_text(text: str) -> SummaryText | Rejected[SummaryTextRejection]:
    stripped = text.strip()
    if not stripped:
        return Rejected("summary_blank")
    if len(stripped) > SUMMARY_MAX_LENGTH:
        return Rejected("summary_too_long")
    return SummaryText(stripped)


def day_of(at: datetime) -> date:
    """The date of a moment in its own time zone: the day where the reader is."""
    return at.date()


def start_reading(
    session_id: ReadingSessionId,
    reader: AccountId,
    book: BookId,
    at: datetime,
    goals: Iterable[Skill] = (),
) -> Reading:
    return Reading(id=session_id, reader=reader, book=book, started_at=at, goals=goals_of(goals))


def dated(session: Reading) -> Reading:
    """The reading session with its day. `started_at` holds the time zone of the device."""
    return replace(session, day=day_of(session.started_at))


def stop_reading(
    session: ReadingSession, at: datetime
) -> AwaitingSummary | Rejected[StopRejection]:
    match session:
        case Reading():
            if at < session.started_at:
                return Rejected("reading_session_stopped_before_start")
            return AwaitingSummary(
                id=session.id,
                reader=session.reader,
                book=session.book,
                started_at=session.started_at,
                stopped_at=at,
                goals=session.goals,
                day=session.day,
            )
        case AwaitingSummary():
            if at == session.stopped_at:
                return session
            return Rejected("reading_session_not_reading")
        case Completed() | CompletedWithoutSummary():
            return Rejected("reading_session_not_reading")
        case _:
            assert_never(session)


def complete_with_summary(
    session: ReadingSession, summary_id: SummaryId, text: str, at: datetime
) -> Completed | Rejected[SummaryRejection]:
    match session:
        case AwaitingSummary():
            parsed = parse_summary_text(text)
            if isinstance(parsed, Rejected):
                return parsed
            if at < session.stopped_at:
                return Rejected("summary_written_before_stop")
            return Completed(
                id=session.id,
                reader=session.reader,
                book=session.book,
                started_at=session.started_at,
                stopped_at=session.stopped_at,
                summary=Summary(id=summary_id, text=parsed, written_at=at),
                goals=session.goals,
                day=session.day,
            )
        case Completed():
            if text.strip() == session.summary.text and at == session.summary.written_at:
                return session
            return Rejected("reading_session_not_awaiting_summary")
        case Reading() | CompletedWithoutSummary():
            return Rejected("reading_session_not_awaiting_summary")
        case _:
            assert_never(session)


def complete_without_summary(
    session: ReadingSession, at: datetime
) -> CompletedWithoutSummary | Rejected[CompletionRejection]:
    match session:
        case AwaitingSummary():
            if at < session.stopped_at:
                return Rejected("reading_session_completed_before_stop")
            return CompletedWithoutSummary(
                id=session.id,
                reader=session.reader,
                book=session.book,
                started_at=session.started_at,
                stopped_at=session.stopped_at,
                completed_at=at,
                goals=session.goals,
                day=session.day,
            )
        case CompletedWithoutSummary():
            if at == session.completed_at:
                return session
            return Rejected("reading_session_not_awaiting_summary")
        case Reading() | Completed():
            return Rejected("reading_session_not_awaiting_summary")
        case _:
            assert_never(session)
