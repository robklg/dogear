"""Reading sessions and the summaries that complete them.

A reading session is ``Reading`` while its timer runs and ``AwaitingSummary``
while it stands, until it is completed, which is ``Completed`` with a summary
or ``CompletedWithoutSummary``. A transition returns the next state and leaves
its input unchanged. Each pause of the timer divides the session into reading
intervals.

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
# A mark that ends a sentence or a part of one. A hyphen at a word is none: "two- and three-legged".
CLAUSE_ENDS = frozenset(".,;:!?\u2026\u2013\u2014")

type Framing = Literal["whole", "partial", "clipped"]
type Legibility = Literal["clear", "partly", "poor"]
FRAMINGS: tuple[Framing, ...] = ("whole", "partial", "clipped")
LEGIBILITIES: tuple[Legibility, ...] = ("clear", "partly", "poor")
# The edge of the photo at which the top of a page lies.
type Orientation = Literal["top", "right", "bottom", "left"]
ORIENTATIONS: tuple[Orientation, ...] = ("top", "right", "bottom", "left")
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
type ReadingIntervalsRejection = Literal[
    "reading_session_completed", "reading_intervals_out_of_order"
]


@dataclass(frozen=True, slots=True)
class Pause:
    """The time between two reading intervals of one reading session."""

    stopped_at: datetime
    resumed_at: datetime
    # The day of the reading interval that starts at `resumed_at`.
    day: date | None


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
    # In order, in every state. None of them without a pause.
    pauses: tuple[Pause, ...] = ()


@dataclass(frozen=True, slots=True)
class AwaitingSummary:
    id: ReadingSessionId
    reader: AccountId
    book: BookId
    started_at: datetime
    # The last stop.
    stopped_at: datetime
    goals: tuple[Skill, ...] = ()
    day: date | None = None
    pauses: tuple[Pause, ...] = ()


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
    pauses: tuple[Pause, ...] = ()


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
    pauses: tuple[Pause, ...] = ()


type UnfinishedReadingSession = Reading | AwaitingSummary
# A completed reading session is one that was handed in.
type HandedInReadingSession = Completed | CompletedWithoutSummary
type ReadingSession = UnfinishedReadingSession | HandedInReadingSession


@dataclass(frozen=True, slots=True)
class ReadingInterval:
    """The time from one start of the timer to the next stop."""

    started_at: datetime
    stopped_at: datetime
    day: date | None


@dataclass(frozen=True, slots=True)
class GivenInterval:
    """A reading interval as a device sends it. One without a stop still runs."""

    started_at: datetime
    stopped_at: datetime | None


def intervals_of(session: ReadingSession) -> tuple[ReadingInterval, ...]:
    """The reading intervals that ended, in order."""
    starts = [(session.started_at, session.day)]
    starts.extend((pause.resumed_at, pause.day) for pause in session.pauses)
    stops = [pause.stopped_at for pause in session.pauses]
    if not isinstance(session, Reading):
        stops.append(session.stopped_at)
    # A running interval has no stop, so it is left out.
    return tuple(
        ReadingInterval(started_at, stopped_at, day)
        for (started_at, day), stopped_at in zip(starts, stops, strict=False)
    )


def last_stop_of(session: ReadingSession) -> datetime | None:
    intervals = intervals_of(session)
    return intervals[-1].stopped_at if intervals else None


def moment(at: datetime) -> datetime:
    """By UTC: two moments of one time zone compare and subtract as a clock on the wall shows."""
    return at.astimezone(UTC)


def in_order(started_at: datetime, given: Sequence[GivenInterval]) -> bool:
    """Whether a list starts at the start of the session and its moments follow each other."""
    if not given or moment(given[0].started_at) != moment(started_at):
        return False
    before: datetime | None = None
    for place, interval in enumerate(given):
        start = moment(interval.started_at)
        if before is not None and start < before:
            return False
        if interval.stopped_at is None:
            return place == len(given) - 1
        before = moment(interval.stopped_at)
        if before < start:
            return False
    return True


def union_of(
    recorded: Sequence[ReadingInterval], given: Sequence[ReadingInterval]
) -> Sequence[ReadingInterval]:
    """The time of both lists, each moment once. Those that only touch stay two.

    For an equal start the day of the recorded interval holds.
    """
    found: list[ReadingInterval] = []
    # One of no length comes first among those of its start, and a recorded one before a given one.
    ordered = sorted(
        [(each, 0) for each in recorded] + [(each, 1) for each in given],
        key=lambda each: (
            moment(each[0].started_at),
            moment(each[0].stopped_at) > moment(each[0].started_at),
            each[1],
        ),
    )
    for interval, _ in ordered:
        last = found[-1] if found else None
        same = last is not None and (
            moment(last.started_at),
            moment(last.stopped_at),
        ) == (moment(interval.started_at), moment(interval.stopped_at))
        if last is None or not (same or moment(interval.started_at) < moment(last.stopped_at)):
            found.append(interval)
        elif moment(interval.stopped_at) > moment(last.stopped_at):
            found[-1] = replace(last, stopped_at=interval.stopped_at)
    return found


def running_interval(
    session: UnfinishedReadingSession, given: Sequence[GivenInterval]
) -> Sequence[tuple[datetime, date | None]]:
    """The starts that run, of the recorded state and of a given list, each with its day."""
    found: list[tuple[datetime, date | None]] = []
    if isinstance(session, Reading):
        found.append(running_since(session))
    if given[-1].stopped_at is None:
        found.append((given[-1].started_at, day_of(given[-1].started_at)))
    return found


def running_since(session: Reading) -> tuple[datetime, date | None]:
    """The start of the running interval of the recorded state, with its day."""
    last = session.pauses[-1] if session.pauses else None
    return (session.started_at, session.day) if last is None else (last.resumed_at, last.day)


def record_timer(
    session: ReadingSession, given: Sequence[GivenInterval]
) -> Reading | AwaitingSummary | Rejected[ReadingIntervalsRejection]:
    """The union of the recorded reading intervals and those that a device sends.

    Where nothing is new, the session itself is returned.
    """
    match session:
        case Completed() | CompletedWithoutSummary():
            return Rejected("reading_session_completed")
        case Reading() | AwaitingSummary():
            if not in_order(session.started_at, given):
                return Rejected("reading_intervals_out_of_order")
        case _:
            assert_never(session)
    # A running interval keeps its day when its stop arrives, also with another offset (SES-015).
    days: dict[datetime, date | None] = {}
    if isinstance(session, Reading):
        start, day = running_since(session)
        days[moment(start)] = day
    ended = union_of(
        intervals_of(session),
        [
            ReadingInterval(
                each.started_at,
                each.stopped_at,
                days.get(moment(each.started_at), day_of(each.started_at)),
            )
            for each in given
            if each.stopped_at is not None
        ],
    )
    # A running start before the last stop, or of an interval that ended, is from an older list.
    runs = [
        (start, day)
        for start, day in running_interval(session, given)
        if not ended
        or (
            moment(start) >= moment(ended[-1].stopped_at)
            and all(moment(each.started_at) != moment(start) for each in ended)
        )
    ]
    resumed = [(each.started_at, each.day) for each in ended[1:]]
    pauses: list[Pause] = [
        Pause(before.stopped_at, start, day)
        for before, (start, day) in zip(ended, resumed, strict=False)
    ]
    if runs:
        running = min(runs, key=lambda each: moment(each[0]))
        if ended:
            pauses.append(Pause(ended[-1].stopped_at, *running))
        result: Reading | AwaitingSummary = Reading(
            id=session.id,
            reader=session.reader,
            book=session.book,
            started_at=session.started_at,
            goals=session.goals,
            day=session.day,
            pauses=tuple(pauses),
        )
    else:
        result = AwaitingSummary(
            id=session.id,
            reader=session.reader,
            book=session.book,
            started_at=session.started_at,
            stopped_at=ended[-1].stopped_at,
            goals=session.goals,
            day=session.day,
            pauses=tuple(pauses),
        )
    return session if result == session else result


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
    orientation: Orientation | None = None


@dataclass(frozen=True, slots=True)
class Page:
    """One page as a model read it. A picture or a blank page has no words and an empty text.

    An earlier version removed the text of some pages, and stored no framing and no legibility.
    The orientation is None where the page reader named none.
    """

    number: int | None
    words: int
    digest: PageDigest
    text: PageText | None
    framing: Framing | None
    legibility: Legibility | None
    orientation: Orientation | None = None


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
    return [word for run in joined.split() if (word := folded(run))]


def folded(run: str) -> str:
    """A run between spaces as it is compared: its letters and digits, without case."""
    return "".join(letter for letter in run.casefold() if letter.isalnum())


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
    return [(folded(word), number) for word, number in printed_words(pages)]


def printed_words(pages: Sequence[Page]) -> Words:
    """The words of `words_of` as they are printed, each with the number of its page.

    A word that a line break or a page break divides is one word, without its hyphen.
    A dash separates two words. A mark that ends a clause and stands apart, a dash
    too, is kept with the word before it. A hyphen that stands apart is a dash, and is
    kept as an en dash, which tells it from the hyphen of a word.
    """
    words: Words = []
    divided = False
    for page in pages:
        text = page.text or ""
        spaced = DASH.sub(r" \g<0> ", text)
        joined = HYPHENATION.sub("", normalize("NFC", spaced))
        for run in joined.split():
            if not folded(run):
                # The word before can be on the page before.
                marks = run.replace("-", "\u2013")
                if words and not divided and not CLAUSE_ENDS.isdisjoint(marks):
                    word, number = words[-1]
                    words[-1] = (word + marks, number)
            elif divided and words:
                start, number = words[-1]
                words[-1] = (start.removesuffix("-") + run, number)
                divided = False
            else:
                words.append((run, page.number))
                divided = False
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
            timer = sum(
                (
                    moment(each.stopped_at) - moment(each.started_at)
                    for each in intervals_of(session)
                ),
                timedelta(0),
            )
            if minutes > timer // timedelta(minutes=1):
                return Rejected("reading_time_too_long")
            return StatedReadingTime(session.id, minutes, at)
        case _:
            assert_never(session)


def may_scan(
    session: ReadingSession, scans_so_far: int
) -> ReadingSession | Rejected[ScanRejection]:
    match session:
        case Reading() if not session.pauses:
            return Rejected("reading_session_not_stopped")
        case Reading() | AwaitingSummary() | Completed() | CompletedWithoutSummary():
            if scans_so_far >= SCAN_LIMIT:
                return Rejected("scans_too_many")
            return session
        case _:
            assert_never(session)


def framing_named(name: str) -> Framing | None:
    return next((framing for framing in FRAMINGS if framing == name), None)


def legibility_named(name: str) -> Legibility | None:
    return next((legibility for legibility in LEGIBILITIES if legibility == name), None)


def orientation_named(name: str) -> Orientation | None:
    return next((orientation for orientation in ORIENTATIONS if orientation == name), None)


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
        orientation=read.orientation,
    )


def new_scan(
    scan_id: ScanId,
    session: ReadingSession,
    read: Sequence[ReadPage],
    model: str,
    taken_at: datetime,
) -> Scan | Rejected[PageRejection]:
    """The scan of the pages that a model read, before it is handed in."""
    stopped_at = last_stop_of(session)
    if stopped_at is None:
        raise ValueError(f"reading session {session.id} has no stop for a scan")
    pages = tuple(page for each in read if (page := new_page(each)) is not None)
    if not pages:
        return Rejected("page_not_recognised")
    return Scan(
        id=scan_id,
        session=session.id,
        stopped_at=stopped_at,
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
) -> Reading | AwaitingSummary | Rejected[StopRejection]:
    match session:
        case Reading() | AwaitingSummary():
            # A repeat of an earlier stop, also while the reader reads on.
            if any(at == each.stopped_at for each in intervals_of(session)):
                return session
        case Completed() | CompletedWithoutSummary():
            return Rejected("reading_session_not_reading")
        case _:
            assert_never(session)
    if isinstance(session, AwaitingSummary):
        return Rejected("reading_session_not_reading")
    if at < running_since(session)[0]:
        # Where the timer was started again, an earlier stop is of an interval that another device
        # ended since. It is outdated, not wrong, and the app takes this answer as done.
        if session.pauses and at >= session.started_at:
            return Rejected("reading_session_not_reading")
        return Rejected("reading_session_stopped_before_start")
    return AwaitingSummary(
        id=session.id,
        reader=session.reader,
        book=session.book,
        started_at=session.started_at,
        stopped_at=at,
        goals=session.goals,
        day=session.day,
        pauses=session.pauses,
    )


def without_running(session: Reading | AwaitingSummary) -> AwaitingSummary | None:
    """The session without its running interval, or None where no reading interval ended."""
    if isinstance(session, AwaitingSummary):
        return session
    if not session.pauses:
        return None
    return AwaitingSummary(
        id=session.id,
        reader=session.reader,
        book=session.book,
        started_at=session.started_at,
        stopped_at=session.pauses[-1].stopped_at,
        goals=session.goals,
        day=session.day,
        pauses=session.pauses[:-1],
    )


def complete_with_summary(
    session: ReadingSession, summary_id: SummaryId, text: str, at: datetime
) -> Completed | Rejected[SummaryRejection]:
    match session:
        case Reading() | AwaitingSummary():
            stopped = without_running(session)
            if stopped is None:
                return Rejected("reading_session_not_awaiting_summary")
            parsed = parse_summary_text(text)
            if isinstance(parsed, Rejected):
                return parsed
            if at < stopped.stopped_at:
                return Rejected("summary_written_before_stop")
            return Completed(
                id=stopped.id,
                reader=stopped.reader,
                book=stopped.book,
                started_at=stopped.started_at,
                stopped_at=stopped.stopped_at,
                summary=Summary(id=summary_id, text=parsed, written_at=at),
                goals=stopped.goals,
                day=stopped.day,
                pauses=stopped.pauses,
            )
        case Completed() if (
            text.strip() == session.summary.text and at == session.summary.written_at
        ):
            return session
        case Completed() | CompletedWithoutSummary():
            return Rejected("reading_session_not_awaiting_summary")
        case _:
            assert_never(session)


def add_summary(
    session: CompletedWithoutSummary,
    summary_id: SummaryId,
    text: str,
    at: datetime,
    *,
    answered: bool,
) -> Completed | Rejected[SummaryRejection]:
    """A summary of a reading session that was handed in without one.

    It takes the place of that hand-in, while no question of the session has an answer.
    """
    if answered:
        return Rejected("reading_session_not_awaiting_summary")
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
        pauses=session.pauses,
    )


def complete_without_summary(
    session: ReadingSession, at: datetime
) -> CompletedWithoutSummary | Rejected[CompletionRejection]:
    match session:
        case Reading() | AwaitingSummary():
            stopped = without_running(session)
            if stopped is None:
                return Rejected("reading_session_not_awaiting_summary")
            if at < stopped.stopped_at:
                return Rejected("reading_session_completed_before_stop")
            return CompletedWithoutSummary(
                id=stopped.id,
                reader=stopped.reader,
                book=stopped.book,
                started_at=stopped.started_at,
                stopped_at=stopped.stopped_at,
                completed_at=at,
                goals=stopped.goals,
                day=stopped.day,
                pauses=stopped.pauses,
            )
        case CompletedWithoutSummary():
            if at == session.completed_at:
                return session
            return Rejected("reading_session_not_awaiting_summary")
        case Completed():
            return Rejected("reading_session_not_awaiting_summary")
        case _:
            assert_never(session)
