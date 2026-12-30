"""Recording reading sessions: the start, the stop, the pages and the summary.

The device of the reader records each moment and repeats a request until it
is confirmed. Every use case therefore answers a repeat with the recorded
state, and stores a fact once.
"""

import asyncio
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import date, datetime
from typing import Final, Literal, assert_never

from dogear_application.ports import (
    STORY_NOTE_WAIT,
    WAIT_FOR_PAGES,
    AskedWord,
    Clock,
    Database,
    Identifiers,
    KeptAnswer,
    KeptPhoto,
    PageBreakChecker,
    PageReader,
    PageReaderRejection,
    RawAnswer,
    RawAnswerKind,
    RawAnswerModels,
    ReadPages,
    UnderlineFinder,
    UnderlineRejection,
    UnitOfWork,
    WithRawAnswers,
)
from dogear_application.quiz import QuizView, history_of, quiz_of, reader_asked_about
from dogear_derived.missing import (
    MissingBetween,
    breaks_to_check,
    missing_between_photos,
    missing_pages,
)
from dogear_derived.reading import (
    MissingPages,
    PagesOfPhoto,
    PhotoToRetake,
    last_page,
    pages_of_photos,
    photos_not_used,
    photos_to_retake,
    read_count,
)
from dogear_derived.words import CollectionWord, collection_word, day_of, held_by, named_in
from dogear_domain.accounts import Account, ReaderRejection
from dogear_domain.assessment import AnswerRejection, answer_question
from dogear_domain.books import Book
from dogear_domain.identifiers import (
    AccountId,
    BookId,
    QuestionId,
    ReadingSessionId,
    ScanId,
    SummaryId,
    UnknownWordId,
)
from dogear_domain.language import Language, LanguageRejection, parse_language
from dogear_domain.photo import Photo, PhotoFault, parse_photo
from dogear_domain.reading import (
    AwaitingSummary,
    Completed,
    CompletedWithoutSummary,
    CompletionRejection,
    DiscardRejection,
    FinishedBook,
    GivenInterval,
    HandedInReadingSession,
    Page,
    PageBreak,
    PageRejection,
    Reading,
    ReadingIntervalsRejection,
    ReadingSession,
    ReadingTimeRejection,
    Scan,
    ScanRejection,
    StopRejection,
    SummaryRejection,
    add_summary,
    complete_with_summary,
    complete_without_summary,
    dated,
    last_stop_of,
    may_discard,
    may_scan,
    new_scan,
    record_timer,
    start_reading,
    state_reading_time,
    stop_reading,
    word_key,
    words_of,
)
from dogear_domain.rejection import Rejected
from dogear_domain.skills import Skill
from dogear_domain.words import Way, named_words, usable_word

# The answers on the page breaks between photos can bring others to check, and those bring none.
CHECK_ROUNDS = 2
# Whether a model looks for pencil underlines on a photo. `evals/underline_decision.py`
# states when it is good enough for that.
FIND_UNDERLINES: Final[bool] = True

# The unknown words of a hand-in, each with the way in which it was named.
type GivenWords = Sequence[tuple[str, Way]]

type Unknown = Literal["reading_session_unknown"]
type PagesCompleteRejection = LanguageRejection | Unknown | Literal["reading_session_not_completed"]
type AnswerQuestionRejection = Unknown | AnswerRejection | Literal["question_unknown"]
type BookRefusal = Literal["book_unknown"]
type StartRejection = BookRefusal | Literal["reading_session_conflict", "reading_session_discarded"]
type PagePhotoRejection = Literal["page_photo_too_large", "page_photo_malformed"]
type NewScanRejection = (
    PagePhotoRejection
    | PageReaderRejection
    | PageRejection
    | ScanRejection
    | Literal["scan_conflict"]
    | Unknown
)


@dataclass(frozen=True, slots=True)
class ReadingSessionView:
    """A reading session with what is known of it.

    That is its questions and score, once it is handed in, and what was read
    on its pages, once one is scanned.
    """

    session: ReadingSession
    quiz: QuizView | None = None
    words_read: int | None = None
    pages_read: int | None = None
    last_page: int | None = None
    photos_to_retake: Sequence[PhotoToRetake] = ()
    photos_not_used: Sequence[ScanId] = ()
    photo_pages: Sequence[PagesOfPhoto] = ()
    missing_pages: Sequence[MissingPages] = ()
    missing_between: Sequence[MissingBetween] = ()
    # What the word questions of the quiz ask about, for each word that is stored.
    words: Mapping[UnknownWordId, AskedWord] = field(default_factory=dict[UnknownWordId, AskedWord])


async def owned_session(
    work: UnitOfWork, reader: AccountId, session_id: ReadingSessionId
) -> ReadingSession | Rejected[Unknown]:
    """Hold a session for a transition.

    A session of another account gets the answer of a session that does not exist.
    """
    return owned(await work.reading_sessions.get(session_id), reader)


def owned(session: ReadingSession | None, reader: AccountId) -> ReadingSession | Rejected[Unknown]:
    if session is None or session.reader != reader:
        return Rejected("reading_session_unknown")
    return session


async def not_readable(
    work: UnitOfWork, reader: AccountId, book: BookId
) -> Rejected[BookRefusal] | None:
    """Why the account may not read in the book (BOOK-016), or None for a book of its own.

    The book is held, for a write that names it.
    """
    # A deletion and this write take turns, so this one sees what that one left.
    await work.books.hold(book)
    if await work.books.is_seen(book, reader, every_book=False):
        return None
    return Rejected("book_unknown")


def with_intervals(
    session: ReadingSession, given: Sequence[GivenInterval] | None
) -> ReadingSession | Rejected[ReadingIntervalsRejection]:
    """The session with the intervals of a hand-in. A completed one keeps what it has."""
    if given is None or isinstance(session, Completed | CompletedWithoutSummary):
        return session
    return record_timer(session, given)


async def view_of(work: UnitOfWork, session: ReadingSession) -> ReadingSessionView:
    # Before the first stop no photo can show anything.
    if isinstance(session, Reading) and not session.pauses:
        return ReadingSessionView(session)
    scans = await work.pages.history(session.reader, session.book)
    quiz = None
    if isinstance(session, Completed | CompletedWithoutSummary):
        account = await work.accounts.account(session.reader)
        if account is None:
            raise LookupError(f"reading session {session.id} names no stored account")
        quiz = await quiz_of(work, await history_of(work, account), session)
    words: Mapping[UnknownWordId, AskedWord] = {}
    if quiz is not None and any(each.question.kind == "word" for each in quiz.questions):
        words = await work.unknown_words.asked_in(session.id)
    if not any(scan.session == session.id and scan.pages for scan in scans):
        return ReadingSessionView(session, quiz, words=words)
    breaks = await work.page_breaks.of_session(session.id)
    count = read_count(scans, session.id)
    return ReadingSessionView(
        session,
        quiz,
        words_read=count.words,
        pages_read=count.pages,
        last_page=last_page(scans, session.id),
        photos_to_retake=photos_to_retake(scans, session.id),
        photos_not_used=photos_not_used(scans, session.id),
        photo_pages=pages_of_photos(scans, session.id),
        missing_pages=missing_pages(scans, session.id, breaks),
        missing_between=missing_between_photos(scans, session.id, breaks),
        words=words,
    )


@dataclass(frozen=True, slots=True)
class RecordedReadingSession:
    """A handed-in reading session of a reader, as a parent is told of it."""

    view: ReadingSessionView
    book: Book
    day: date
    # None where the reader did not look for unknown words.
    words: Sequence[CollectionWord] | None


async def words_named_in(
    work: UnitOfWork, reader: AccountId, session_id: ReadingSessionId
) -> Sequence[CollectionWord] | None:
    """The unknown words named in the reading session, with its own explanations of them."""
    if session_id not in await work.unknown_words.of_sessions([session_id]):
        return None
    named = named_in(
        await work.unknown_words.of_reader(reader),
        await work.unknown_words.askings(reader),
        session_id,
    )
    explanations = await work.unknown_words.explanations(
        [naming.id for word in named for naming in word.namings]
    )
    return tuple(collection_word(word, explanations) for word in named)


@dataclass(frozen=True, slots=True)
class HouseholdReadingSessionUseCases:
    """What a parent is told of one reading session. It reads, and can reach no model."""

    database: Database

    async def of_reader(
        self, principal: Account, account_id: AccountId, session_id: ReadingSessionId
    ) -> RecordedReadingSession | Rejected[ReaderRejection | Unknown]:
        async with self.database.begin() as work:
            reader = await reader_asked_about(work, principal, account_id)
            if isinstance(reader, Rejected):
                return reader
            session = owned(await work.reading_sessions.read(session_id), reader.id)
            if isinstance(session, Rejected):
                return session
            if not isinstance(session, Completed | CompletedWithoutSummary):
                return Rejected("reading_session_unknown")
            view = await view_of(work, session)
            words = await words_named_in(work, reader.id, session_id)
            book = await work.books.get(session.book)
            if book is None:
                raise LookupError(f"book {session.book} is not stored")
        return RecordedReadingSession(view, book, day_of(session.day, session.started_at), words)


def underlined_on(found: Sequence[str], pages: Sequence[Page]) -> tuple[str, ...]:
    """The words that a model saw a line under, each once, of those that the pages hold."""
    text = [words_of(pages)]
    held: dict[str, str] = {}
    for each in found:
        word = usable_word(each)
        if word is not None and held_by(text, word):
            _ = held.setdefault(word_key(word), word)
    return tuple(held.values())


def page_photo_rejection(fault: PhotoFault) -> PagePhotoRejection:
    match fault:
        case "too_large":
            return "page_photo_too_large"
        case "malformed":
            return "page_photo_malformed"
        case _:
            assert_never(fault)


def recorded_scan(scan: Scan, session_id: ReadingSessionId) -> Scan | Rejected[NewScanRejection]:
    """A repeat gets the recorded scan; an identifier of another session is a conflict."""
    return scan if scan.session == session_id else Rejected("scan_conflict")


@dataclass(frozen=True, slots=True)
class Timed:
    """The reading session that is handed in, with the reading intervals that its device sends."""

    session: ReadingSessionId
    intervals: Sequence[GivenInterval]


def session_and_intervals(
    handed_in: ReadingSessionId | Timed,
) -> tuple[ReadingSessionId, Sequence[GivenInterval] | None]:
    if isinstance(handed_in, Timed):
        return handed_in.session, handed_in.intervals
    return handed_in, None


@dataclass(frozen=True, slots=True)
class Retake:
    """The identifier of a new photo, and that of the photo that it is taken in place of.

    Where that photo is missing, the new one is a photo like any other.
    """

    scan: ScanId
    of: ScanId


@dataclass(frozen=True, slots=True)
class PhotoReading:
    """What a photo gave, with the raw answers about it."""

    scanned: Scan | Rejected[NewScanRejection]
    raw_answers: Sequence[tuple[RawAnswerKind, RawAnswer]]


@dataclass(frozen=True, slots=True)
class ReadingUseCases:
    database: Database
    identifiers: Identifiers
    clock: Clock
    page_reader: PageReader
    page_break_checker: PageBreakChecker
    underline_finder: UnderlineFinder
    find_underlines: bool = FIND_UNDERLINES
    # Where the instance has a retention period: they read and find in place of the two above,
    # and the photo and their raw answers are kept.
    raw_models: RawAnswerModels | None = None

    async def start(
        self,
        reader: AccountId,
        session_id: ReadingSessionId,
        book: BookId,
        at: datetime,
        goals: Sequence[Skill] = (),
    ) -> ReadingSessionView | Rejected[StartRejection]:
        """Record the start. A repeat keeps the recorded goals and day, also with other ones."""
        started = dated(start_reading(session_id, reader, book, at, goals))
        async with self.database.begin() as work:
            # Told first: a device that waits for the book would wait for nothing.
            if await work.reading_sessions.is_discarded(session_id):
                return Rejected("reading_session_discarded")
            refusal = await not_readable(work, reader, book)
            if refusal is None and await work.reading_sessions.add(started):
                return ReadingSessionView(started)
            # A repeat of a lost answer counts, also once the book is no longer the reader's.
            recorded = await work.reading_sessions.get(session_id)
            if recorded is not None and (recorded.reader, recorded.book, recorded.started_at) == (
                reader,
                book,
                at,
            ):
                return await view_of(work, recorded)
            return refusal or Rejected("reading_session_conflict")

    async def get(
        self, reader: AccountId, session_id: ReadingSessionId
    ) -> ReadingSessionView | Rejected[Unknown]:
        async with self.database.begin() as work:
            session = owned(await work.reading_sessions.read(session_id), reader)
            if isinstance(session, Rejected):
                return session
            return await view_of(work, session)

    async def unfinished(self, reader: AccountId) -> Sequence[ReadingSessionView]:
        """The reading sessions of the reader not handed in, without what was read in them."""
        async with self.database.begin() as work:
            sessions = await work.reading_sessions.unfinished(reader)
        return [ReadingSessionView(session) for session in sessions]

    async def discard(
        self, reader: AccountId, session_id: ReadingSessionId
    ) -> Rejected[DiscardRejection | Unknown] | None:
        """Delete an unfinished reading session. One that is not stored may still arrive."""
        async with self.database.begin() as work:
            # The hold makes the discard and the storing of a photo take turns.
            session = await work.reading_sessions.get(session_id)
            if session is not None:
                own = owned(session, reader)
                if isinstance(own, Rejected):
                    return own
                unfinished = may_discard(own)
                if isinstance(unfinished, Rejected):
                    return unfinished
            await work.reading_sessions.discard(session_id)
        return None

    async def stop(
        self, reader: AccountId, session_id: ReadingSessionId, at: datetime
    ) -> ReadingSessionView | Rejected[StopRejection | Unknown]:
        async with self.database.begin() as work:
            session = await owned_session(work, reader, session_id)
            if isinstance(session, Rejected):
                return session
            stopped = stop_reading(session, at)
            if isinstance(stopped, Rejected):
                return stopped
            # A repeat of an earlier stop, while the reader reads on, records nothing.
            if stopped != session and isinstance(stopped, AwaitingSummary):
                await work.reading_sessions.record_stop(stopped)
            return ReadingSessionView(stopped)

    async def record_timer(
        self,
        reader: AccountId,
        session_id: ReadingSessionId,
        given: Sequence[GivenInterval],
    ) -> ReadingSessionView | Rejected[ReadingIntervalsRejection | Unknown]:
        """Record the reading intervals that a device sends, with those recorded."""
        async with self.database.begin() as work:
            session = await owned_session(work, reader, session_id)
            if isinstance(session, Rejected):
                return session
            recorded = record_timer(session, given)
            if isinstance(recorded, Rejected):
                return recorded
            if recorded != session:
                await work.reading_sessions.record_timer(recorded)
            return await view_of(work, recorded)

    async def submit_summary(
        self,
        reader: AccountId,
        handed_in: ReadingSessionId | Timed,
        text: str,
        at: datetime,
        words: GivenWords | None = None,
    ) -> ReadingSessionView | Rejected[SummaryRejection | ReadingIntervalsRejection | Unknown]:
        session_id, intervals = session_and_intervals(handed_in)
        async with self.database.begin() as work:
            session = await owned_session(work, reader, session_id)
            if isinstance(session, Rejected):
                return session
            timed = with_intervals(session, intervals)
            if isinstance(timed, Rejected):
                return timed
            summary_id = SummaryId(self.identifiers.new())
            if isinstance(timed, CompletedWithoutSummary):
                # The hold on the session makes this and an answer take turns.
                answered = bool(await work.assessments.answers(session_id))
                added = add_summary(timed, summary_id, text, at, answered=answered)
                if isinstance(added, Rejected):
                    return added
                # The hand-in stored all else already (SES-022).
                await work.reading_sessions.record_summary(added)
                return await view_of(work, added)
            completed = complete_with_summary(timed, summary_id, text, at)
            if isinstance(completed, Rejected):
                return completed
            if completed != session:
                # The summary and its pending assessment are stored together or not at all.
                now = self.clock.now()
                await work.reading_sessions.record_summary(completed)
                await self._record_words(work, completed, words, now)
                await work.pages.hand_in(session_id, now)
                await work.assessments.enqueue(session_id, now + WAIT_FOR_PAGES)
            return await view_of(work, completed)

    async def complete_without_summary(
        self,
        reader: AccountId,
        handed_in: ReadingSessionId | Timed,
        at: datetime,
        words: GivenWords | None = None,
    ) -> ReadingSessionView | Rejected[CompletionRejection | ReadingIntervalsRejection | Unknown]:
        """Hand in a reading session without a summary. Who may do so, the app decides."""
        session_id, intervals = session_and_intervals(handed_in)
        async with self.database.begin() as work:
            session = await owned_session(work, reader, session_id)
            if isinstance(session, Rejected):
                return session
            timed = with_intervals(session, intervals)
            if isinstance(timed, Rejected):
                return timed
            completed = complete_without_summary(timed, at)
            if isinstance(completed, Rejected):
                return completed
            if completed != session:
                now = self.clock.now()
                await work.reading_sessions.record_completion(completed)
                await self._record_words(work, completed, words, now)
                await work.pages.hand_in(session_id, now)
                await work.assessments.enqueue(session_id, now + WAIT_FOR_PAGES)
            return await view_of(work, completed)

    async def _record_words(
        self,
        work: UnitOfWork,
        session: HandedInReadingSession,
        words: GivenWords | None,
        at: datetime,
    ) -> None:
        """Store the words of a first hand-in. None where the reader was not asked for them."""
        if words is None or "vocabulary" not in session.goals:
            return
        await work.unknown_words.add(
            named_words(
                session.id, words, word_key, lambda: UnknownWordId(self.identifiers.new()), at
            )
        )

    async def pages_complete(
        self, reader: AccountId, session_id: ReadingSessionId, code: str
    ) -> Rejected[PagesCompleteRejection] | None:
        """Every photo of a handed-in reading session has its answer, so it can be assessed."""
        language = parse_language(code)
        if isinstance(language, Rejected):
            return language
        async with self.database.begin() as work:
            session = await owned_session(work, reader, session_id)
            if isinstance(session, Rejected):
                return session
            if not isinstance(session, Completed | CompletedWithoutSummary):
                return Rejected("reading_session_not_completed")
            await work.assessments.release(session_id, language, self.clock.now())
        return None

    async def answer(
        self, reader: AccountId, session_id: ReadingSessionId, question_id: QuestionId, option: int
    ) -> ReadingSessionView | Rejected[AnswerQuestionRejection]:
        """Record the answer of the reader to one question on their reading session."""
        async with self.database.begin() as work:
            session = await owned_session(work, reader, session_id)
            if isinstance(session, Rejected):
                return session
            assessment = await work.assessments.of_session(session_id)
            questions = () if assessment is None else assessment.questions
            question = next((each for each in questions if each.id == question_id), None)
            if question is None:
                return Rejected("question_unknown")
            answers = await work.assessments.answers(session_id)
            recorded = next((each for each in answers if each.question == question_id), None)
            answered = answer_question(question, recorded, option, self.clock.now())
            if isinstance(answered, Rejected):
                return answered
            if answered != recorded:
                await work.assessments.add_answer(answered)
            return await view_of(work, session)

    async def state_reading_time(
        self, reader: AccountId, session_id: ReadingSessionId, minutes: int
    ) -> ReadingSessionView | Rejected[ReadingTimeRejection | Unknown]:
        """Record how long the reader says they read in a handed-in reading session."""
        async with self.database.begin() as work:
            session = await owned_session(work, reader, session_id)
            if isinstance(session, Rejected):
                return session
            stated = state_reading_time(session, minutes, self.clock.now())
            if isinstance(stated, Rejected):
                return stated
            await work.reading_sessions.record_reading_time(stated)
            return await view_of(work, session)

    async def scan(
        self,
        reader: AccountId,
        session_id: ReadingSessionId,
        new: ScanId | Retake,
        content: bytes,
        taken_at: datetime,
    ) -> Scan | Rejected[NewScanRejection]:
        """Have the pages of a photo read and store what was read.

        The photo itself is stored only as a kept photo, before it is read. No
        unit of work is open while the page reader is asked, nor while page
        breaks are checked. The pages are stored by then, whatever the check gives.
        """
        scan_id, retake_of = (new.scan, new.of) if isinstance(new, Retake) else (new, None)
        photo = parse_photo(content)
        if isinstance(photo, Rejected):
            return Rejected(page_photo_rejection(photo.code))
        async with self.database.begin() as work:
            # A photo that is kept and its removal take turns, so the session is held for it.
            find = (
                work.reading_sessions.read if self.raw_models is None else work.reading_sessions.get
            )
            session = owned(await find(session_id), reader)
            if isinstance(session, Rejected):
                return session
            recorded = await work.pages.scan(scan_id)
            stopped = may_scan(session, await work.pages.count(session_id))
            book = await work.books.get(session.book)
            is_read = recorded is None and not isinstance(stopped, Rejected)
            if self.raw_models is not None and is_read:
                await work.kept.add_photo(KeptPhoto(scan_id, session_id, photo, self.clock.now()))
        if recorded is not None:
            repeated = recorded_scan(recorded, session_id)
            if isinstance(repeated, Scan):
                # The first request may still wait for its page breaks, or got no answer on them.
                await self._check_page_breaks(session_id)
            return repeated
        if isinstance(stopped, Rejected):
            return stopped
        if book is None:
            raise LookupError(f"reading session {session_id} names no stored book")
        read = await self._read(photo, book.language, scan_id, stopped, taken_at)
        await self._keep_answers(session_id, scan_id, read.raw_answers)
        scanned = read.scanned
        if isinstance(scanned, Rejected):
            return scanned
        stored = await self._store(reader, session_id, replace(scanned, retake_of=retake_of))
        if isinstance(stored, Scan):
            await self._check_page_breaks(session_id)
        return stored

    async def _keep_answers(
        self,
        session_id: ReadingSessionId,
        scan_id: ScanId,
        answers: Sequence[tuple[RawAnswerKind, RawAnswer]],
    ) -> None:
        """Keep the raw answers about a photo, where the photo is still kept."""
        if not answers:
            return
        async with self.database.begin() as work:
            # The hold makes this and the removal of the photo take turns.
            if await work.reading_sessions.get(session_id) is None:
                return
            now = self.clock.now()
            await work.kept.add_answers(
                [
                    KeptAnswer(self.identifiers.new(), session_id, scan_id, kind, raw, now)
                    for kind, raw in answers
                ]
            )

    async def _check_page_breaks(self, session_id: ReadingSessionId) -> None:
        """Have the page breaks checked that can change which pages are missing.

        Without an answer the page numbers alone decide, as before the check.
        """
        for _ in range(CHECK_ROUNDS):
            async with self.database.begin() as work:
                session = await work.reading_sessions.read(session_id)
                if session is None:
                    return
                scans = await work.pages.history(session.reader, session.book)
                known = await work.page_breaks.of_session(session_id)
                book = await work.books.get(session.book)
            if book is None:
                raise LookupError(f"reading session {session_id} names no stored book")
            wanted = breaks_to_check(scans, session_id, known)
            answers = await asyncio.gather(
                *(self._checked(book.language, first, second) for first, second in wanted)
            )
            found = [answer for answer in answers if answer is not None]
            if found:
                await self._store_page_breaks(session_id, found)
            if not wanted or len(found) < len(wanted):
                return

    async def _checked(self, language: Language, first: Page, second: Page) -> PageBreak | None:
        if first.text is None or second.text is None:
            return None
        checked = await self.page_break_checker.check(language, first.text, second.text)
        if isinstance(checked, Rejected):
            return None
        return PageBreak(
            first.digest, second.digest, checked.answer, checked.model, checked.instructions
        )

    async def _store_page_breaks(
        self, session_id: ReadingSessionId, found: Sequence[PageBreak]
    ) -> None:
        async with self.database.begin() as work:
            # The hold makes this and the discard of the reading session take turns.
            if await work.reading_sessions.get(session_id) is None:
                return
            added = [await work.page_breaks.add(session_id, each) for each in found]
            if any(added):
                # The answers can change where the passage of the notes is divided.
                await self._mark_story_notes(work, session_id)

    async def _pages_of(
        self, photo: Photo, language: Language
    ) -> WithRawAnswers[ReadPages | Rejected[PageReaderRejection]]:
        if self.raw_models is None:
            return WithRawAnswers(await self.page_reader.read(photo, language))
        return await self.raw_models.read_pages(photo, language)

    async def _underlines_of(
        self, photo: Photo
    ) -> WithRawAnswers[Sequence[str] | Rejected[UnderlineRejection]]:
        if self.raw_models is None:
            return WithRawAnswers(await self.underline_finder.find(photo))
        return await self.raw_models.find_underlines(photo)

    async def _read(
        self,
        photo: Photo,
        language: Language,
        scan_id: ScanId,
        session: ReadingSession,
        taken_at: datetime,
    ) -> PhotoReading:
        """The scan of a photo, with the raw answers about it."""
        search = None
        if self.find_underlines and "vocabulary" in session.goals:
            search = asyncio.create_task(self._underlines_of(photo))
        # A photo whose pages are not read is answered without a wait for the search.
        try:
            read = await self._pages_of(photo, language)
            answers: list[tuple[RawAnswerKind, RawAnswer]] = [
                ("page_reading", each) for each in read.raw_answers
            ]
            scanned: Scan | Rejected[NewScanRejection] = (
                read.answer
                if isinstance(read.answer, Rejected)
                else new_scan(scan_id, session, read.answer.pages, read.answer.model, taken_at)
            )
            if search is None or (isinstance(scanned, Rejected) and not search.done()):
                return PhotoReading(scanned, answers)
            # The adapter of the finder ends the search after its time limit.
            found = await search
            answers.extend([("underlines", each) for each in found.raw_answers])
            if isinstance(scanned, Rejected) or isinstance(found.answer, Rejected):
                return PhotoReading(scanned, answers)
            underlined = underlined_on(found.answer, scanned.pages)
            return PhotoReading(replace(scanned, underlined=underlined), answers)
        finally:
            if search is not None:
                _ = search.cancel()

    async def _store(
        self, reader: AccountId, session_id: ReadingSessionId, scan: Scan
    ) -> Scan | Rejected[NewScanRejection]:
        async with self.database.begin() as work:
            # The hold makes two photos of one session take turns.
            session = await owned_session(work, reader, session_id)
            if isinstance(session, Rejected):
                return session
            recorded = await work.pages.scan(scan.id)
            if recorded is not None:
                return recorded_scan(recorded, session_id)
            stopped = may_scan(session, await work.pages.count(session_id))
            if isinstance(stopped, Rejected):
                return stopped
            is_handed_in = isinstance(stopped, Completed | CompletedWithoutSummary)
            stored = replace(scan, handed_in_at=self.clock.now() if is_handed_in else None)
            if not await work.pages.add(stored):
                return Rejected("scan_conflict")
            await self._mark_story_notes(work, session_id)
            return stored

    async def _mark_story_notes(self, work: UnitOfWork, session_id: ReadingSessionId) -> None:
        """The passage changed, so the story notes of the reading session are written again."""
        due = self.clock.now() + STORY_NOTE_WAIT
        await work.story_notes.mark(session_id, self.identifiers.new(), due)

    async def remove_scan(
        self, reader: AccountId, session_id: ReadingSessionId, scan_id: ScanId
    ) -> Rejected[Unknown | Literal["scan_conflict"]] | None:
        """Remove the pages of a photo. The photo still counts among those of its session."""
        async with self.database.begin() as work:
            # The hold makes the removal and the storing of a photo take turns.
            session = await owned_session(work, reader, session_id)
            if isinstance(session, Rejected):
                return session
            recorded = await work.pages.scan(scan_id)
            if recorded is None or recorded.session == session_id:
                # Also without a retention period: what was kept before goes with its photo.
                await work.kept.forget_photo(session_id, scan_id)
            if recorded is None:
                # The photo may still be read. A recorded scan without pages keeps them out. Past
                # the bound of SCAN-003 no page of it is stored anyway.
                stopped = may_scan(session, await work.pages.count(session_id))
                stopped_at = last_stop_of(session)
                if not isinstance(stopped, Rejected) and stopped_at is not None:
                    removed = Scan(
                        id=scan_id,
                        session=session_id,
                        stopped_at=stopped_at,
                        handed_in_at=None,
                        taken_at=self.clock.now(),
                        model="",
                        pages=(),
                    )
                    _ = await work.pages.add(removed)
                return None
            if recorded.session != session_id:
                return Rejected("scan_conflict")
            await work.pages.clear(scan_id)
            if recorded.pages:
                await self._mark_story_notes(work, session_id)
        # Also for a repeated removal: the first request may still wait for its page breaks.
        await self._check_page_breaks(session_id)
        return None

    async def finish_book(
        self, reader: AccountId, book: BookId, at: datetime
    ) -> Rejected[BookRefusal] | None:
        """Record that the reader finished the book."""
        async with self.database.begin() as work:
            refusal = await not_readable(work, reader, book)
            if refusal is not None:
                return refusal
            await work.pages.finish(FinishedBook(reader=reader, book=book, finished_at=at))
        return None
