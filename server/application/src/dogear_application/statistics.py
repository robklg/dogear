"""The statistics that an account is shown of what it read.

A parent is told those of a reader too, from the facts of that reader.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Literal

from dogear_application.ports import Database, UnitOfWork
from dogear_application.quiz import ReaderHistory, history_of, quiz_of
from dogear_derived.reading import (
    book_starts,
    bookmarks,
    finished_book_sessions,
    last_page,
    pages_read,
    read_count,
    since_last_finish,
    started_last,
)
from dogear_derived.score import right_inferential_share, understanding, understanding_held
from dogear_derived.speed import measured_speed
from dogear_derived.statistics import (
    DayRead,
    ListedSession,
    SessionFigures,
    Statistic,
    Statistics,
    as_statistics,
    days_read,
    figures,
    minutes_of_days,
    of_listed_session,
    of_reading_session,
    of_session,
    total,
    usual_figures,
)
from dogear_derived.streak import Streak, last_streak
from dogear_derived.words import Learned, WordKey, learned_at, learned_of, learned_up_to
from dogear_domain.accounts import Account, ReaderRejection
from dogear_domain.books import Book
from dogear_domain.identifiers import AccountId, BookId, ReadingSessionId
from dogear_domain.language import Language
from dogear_domain.reading import (
    Completed,
    CompletedWithoutSummary,
    HandedInReadingSession,
    ReadingSession,
)
from dogear_domain.rejection import Rejected
from dogear_domain.words import RecordedWord

# The newest reading sessions that are told over time. It holds more than a year of daily reading.
MOST_SESSIONS_OVER_TIME = 1000
# The reading sessions of a reader that a parent is told at once.
READING_SESSIONS_A_PAGE = 50


async def statistics_of(
    work: UnitOfWork, history: ReaderHistory, session: HandedInReadingSession
) -> Statistics:
    """The statistics of one reading session."""
    quiz = await quiz_of(work, history, session)
    scans = history.facts[session.id].scans
    return of_session(quiz.counted_time, read_count(scans, session.id).pages, quiz.score)


@dataclass(frozen=True, slots=True)
class ReaderWords:
    """The unknown words of a reader, and which of them are learned."""

    named: Sequence[RecordedWord]
    learned: Mapping[WordKey, Learned]


async def words_of(work: UnitOfWork, reader: AccountId) -> ReaderWords:
    named = await work.unknown_words.of_reader(reader)
    return ReaderWords(named, learned_at(named, await work.unknown_words.askings(reader)))


async def statistics_together(
    work: UnitOfWork,
    history: ReaderHistory,
    sessions: Sequence[HandedInReadingSession],
    words: ReaderWords,
) -> Sequence[Statistic]:
    """The statistics of reading sessions of one book, which were prepared."""
    each = [await statistics_of(work, history, session) for session in sessions]
    scans = [scan for session in sessions for scan in history.facts[session.id].scans]
    selected = {session.id for session in sessions}
    return as_statistics(
        total(
            each,
            pages_read(scans, [session.id for session in sessions]),
            days_read=days_read(sessions),
            words_learned=learned_of(words.named, words.learned, selected),
        )
    )


@dataclass(frozen=True, slots=True)
class SessionOverTime:
    """What one handed-in reading session tells for a graph."""

    book: BookId
    day: date
    language: Language
    starts_book: bool
    statistics: Sequence[Statistic]


def day_of_session(session: ReadingSession) -> date:
    """Its day. One that was recorded without a day is at most a date off."""
    return session.started_at.astimezone(UTC).date() if session.day is None else session.day


@dataclass(frozen=True, slots=True)
class Judged:
    """How well one handed-in reading session went, as far as its answers tell."""

    understanding: int | None
    speed: int | None
    right_inferential: int | None


async def judged(
    work: UnitOfWork, history: ReaderHistory, session: HandedInReadingSession
) -> Judged:
    """Of a reading session of this history whose facts were gathered."""
    read = await history.read_of(work, session)
    facts = history.facts[session.id]
    understood = understanding(facts.assessment, facts.answers)
    speed = measured_speed(
        read, history.account.birth_date, understood=understanding_held(understood)
    )
    return Judged(understood, speed, right_inferential_share(facts.assessment, facts.answers))


async def statistics_over_time(
    work: UnitOfWork,
    history: ReaderHistory,
    session: HandedInReadingSession,
    *,
    starts_book: bool,
    learned: Mapping[WordKey, Learned],
) -> SessionOverTime:
    """What a reading session of this history, which was prepared, tells for a graph."""
    time = await history.time_for(work, session)
    went = await judged(work, history, session)
    return SessionOverTime(
        book=session.book,
        day=day_of_session(session),
        language=history.languages[session.book],
        starts_book=starts_book,
        statistics=of_reading_session(
            time.counted,
            went.speed,
            went.understanding,
            went.right_inferential,
            learned_up_to(learned, history.languages[session.book], session.id, session.started_at),
        ),
    )


async def sessions_over_time(
    work: UnitOfWork, history: ReaderHistory, most: int
) -> Sequence[SessionOverTime]:
    """The newest handed-in reading sessions of a history, in the order of their starts."""
    reader = history.account.id
    # Of all of them, so the oldest one that is told is not taken as a start of its book.
    starts = book_starts(history.sessions, await work.pages.all_finishes(reader))
    await history.prepare(work, history.sessions)
    newest = sorted(history.sessions, key=lambda each: (each.started_at, each.id))[-most:]
    learned = (await words_of(work, reader)).learned
    return [
        await statistics_over_time(
            work, history, each, starts_book=each.id in starts, learned=learned
        )
        for each in newest
    ]


async def days_read_of(work: UnitOfWork, history: ReaderHistory) -> Sequence[DayRead]:
    """The newest days read of a history, also of reading sessions not handed in."""
    await history.prepare(work, history.sessions)
    read = [
        (each, await history.streak_time(work, each))
        for each in (*history.sessions, *history.unfinished)
    ]
    return minutes_of_days(read)


@dataclass(frozen=True, slots=True)
class FinishedBookView:
    """A finished book, with the statistics of the last time that the reader read it."""

    book: BookId
    finished_at: datetime
    # Empty without a reading session.
    statistics: Sequence[Statistic]


@dataclass(frozen=True, slots=True)
class StatisticsUseCases:
    database: Database

    async def book_progress(
        self, principal: Account, book_id: BookId
    ) -> Sequence[Statistic] | Rejected[Literal["book_unknown"]]:
        """The statistics of the account in the book since it last finished it."""
        async with self.database.begin() as work:
            if not await work.books.is_seen(book_id, principal.id, every_book=False):
                return Rejected("book_unknown")
            history = await history_of(work, principal)
            sessions = since_last_finish(
                history.sessions, await work.pages.all_finishes(principal.id), book_id
            )
            await history.prepare(work, sessions)
            words = await words_of(work, principal.id)
            return await statistics_together(work, history, sessions, words)

    async def over_time(
        self, principal: Account, most: int = MOST_SESSIONS_OVER_TIME
    ) -> Sequence[SessionOverTime]:
        """The newest handed-in reading sessions of the account, in the order of their starts."""
        async with self.database.begin() as work:
            return await sessions_over_time(work, await history_of(work, principal), most)

    async def days_over_time(self, principal: Account) -> Sequence[DayRead]:
        """The newest days read of the account, also of reading sessions not handed in."""
        async with self.database.begin() as work:
            return await days_read_of(work, await history_of(work, principal))

    async def finished_books(self, principal: Account) -> Sequence[FinishedBookView]:
        """The finished books of the account, the one finished last first."""
        async with self.database.begin() as work:
            history = await history_of(work, principal)
            found = finished_book_sessions(
                history.sessions, await work.pages.all_finishes(principal.id)
            )
            await history.prepare(work, [session for each in found for session in each.sessions])
            words = await words_of(work, principal.id)
            views: list[FinishedBookView] = []
            for each in found:
                statistics = (
                    await statistics_together(work, history, each.sessions, words)
                    if each.sessions
                    else ()
                )
                views.append(FinishedBookView(each.book, each.finished_at, statistics))
        return views


@dataclass(frozen=True, slots=True)
class BookReadLast:
    """The book of the reading session of a reader that started last."""

    book: Book
    # The last page of the bookmark, where it prints a page number.
    last_page: int | None
    finished: bool


@dataclass(frozen=True, slots=True)
class ReadingOverview:
    days: Sequence[DayRead]
    streak: Streak | None
    book_read_last: BookReadLast | None


@dataclass(frozen=True, slots=True)
class ReadingOverTime:
    """The statistics over time of a reader, with the title of each book in them."""

    sessions: Sequence[SessionOverTime]
    titles: Mapping[BookId, str]


async def reader_asked_about(
    work: UnitOfWork, principal: Account, account_id: AccountId
) -> Account | Rejected[ReaderRejection]:
    """The reader whose reading the principal is told (ACC-012)."""
    # Before any lookup, so a reader learns nothing about which accounts exist.
    if principal.role != "parent":
        return Rejected("not_a_parent")
    account = await work.accounts.account(account_id)
    if account is None:
        return Rejected("account_not_found")
    if account.role != "reader":
        return Rejected("account_not_a_reader")
    return account


async def book_read_last(work: UnitOfWork, history: ReaderHistory) -> BookReadLast | None:
    """Of a history whose handed-in reading sessions were prepared."""
    session = started_last((*history.sessions, *history.unfinished))
    if session is None:
        return None
    book = await work.books.get(session.book)
    if book is None:
        raise LookupError(f"book {session.book} is not stored")
    finishes = await work.pages.all_finishes(history.account.id)
    bookmark = bookmarks(history.sessions, finishes).get(book.id)
    page = None
    if bookmark is not None:
        page = last_page(history.facts[bookmark.id].scans, bookmark.id)
    finished = finished_book_sessions(history.sessions, finishes)
    return BookReadLast(book, page, finished=any(each.book == book.id for each in finished))


@dataclass(frozen=True, slots=True)
class ReadingSessionOfReader:
    """A reading session as a parent is told of it."""

    id: ReadingSessionId
    book: Book
    day: date
    started_at: datetime
    handed_in: bool
    statistics: Sequence[Statistic]


@dataclass(frozen=True, slots=True)
class ReadingSessionsPage:
    reading_sessions: Sequence[ReadingSessionOfReader]
    # Whether a next page exists.
    more: bool


async def listed_statistics(
    work: UnitOfWork, history: ReaderHistory, session: ReadingSession
) -> Sequence[Statistic]:
    """Of a reading session of this history. A handed-in one was prepared."""
    time = await history.streak_time(work, session)
    if not isinstance(session, Completed | CompletedWithoutSummary):
        return of_listed_session(ListedSession(time))
    quiz = await quiz_of(work, history, session)
    went = await judged(work, history, session)
    facts = history.facts[session.id]
    return of_listed_session(
        ListedSession(
            time,
            points=None if quiz.score is None else quiz.score.points,
            understanding=went.understanding,
            pages=read_count(facts.scans, session.id).pages,
            speed=went.speed,
            right_inferential=went.right_inferential,
            unknown_words=None if facts.named is None else len(facts.named.words),
        )
    )


@dataclass(frozen=True, slots=True)
class BookOfReader:
    """A book of a reader, with how the reading in it goes."""

    book: Book
    # The last page of the bookmark, where it prints a page number.
    last_page: int | None
    # None while the book is not finished.
    finished_at: datetime | None
    # Those of the latest reading, empty without a handed-in reading session.
    statistics: Sequence[Statistic]
    figures: Sequence[Statistic]
    usual_figures: Sequence[Statistic]


async def figures_told(
    work: UnitOfWork, history: ReaderHistory, session: HandedInReadingSession
) -> SessionFigures:
    """What a reading session of this history, which was prepared, tells for the figures."""
    went = await judged(work, history, session)
    words = (await history.read_of(work, session)).words
    named = history.facts[session.id].named
    unknown = None if named is None or not words else len(named.words)
    return SessionFigures(went.understanding, went.speed, unknown, words)


def in_order_of_reading(history: ReaderHistory, books: Sequence[Book]) -> Sequence[Book]:
    """The book that was started last first, then those not started, the one added last first.

    `books` holds them in the order in which they were added.
    """
    started = sorted(
        (*history.sessions, *history.unfinished), key=lambda each: (each.started_at, each.id)
    )
    newest = {each.book: (each.started_at, each.id) for each in started}
    read = sorted(
        (book for book in books if book.id in newest),
        key=lambda book: newest[book.id],
        reverse=True,
    )
    return [*read, *(book for book in reversed(books) if book.id not in newest)]


async def books_told(work: UnitOfWork, history: ReaderHistory) -> Sequence[BookOfReader]:
    reader = history.account.id
    await history.prepare(work, history.sessions)
    finishes = await work.pages.all_finishes(reader)
    words = await words_of(work, reader)
    finished = {each.book: each for each in finished_book_sessions(history.sessions, finishes)}
    marks = bookmarks(history.sessions, finishes)
    # In the order of their starts, which the usual figures take.
    told = {
        each: await figures_told(work, history, each)
        for each in sorted(history.sessions, key=lambda each: (each.started_at, each.id))
    }
    found: list[BookOfReader] = []
    for book in in_order_of_reading(history, await work.books.list_of(reader)):
        ended = finished.get(book.id)
        latest = (
            since_last_finish(history.sessions, finishes, book.id)
            if ended is None
            else ended.sessions
        )
        mark = marks.get(book.id)
        found.append(
            BookOfReader(
                book,
                None if mark is None else last_page(history.facts[mark.id].scans, mark.id),
                None if ended is None else ended.finished_at,
                await statistics_together(work, history, latest, words) if latest else (),
                figures([told[each] for each in latest]),
                usual_figures(
                    [
                        own
                        for each, own in told.items()
                        if each.book != book.id and history.languages[each.book] == book.language
                    ]
                ),
            )
        )
    return found


@dataclass(frozen=True, slots=True)
class HouseholdReadingUseCases:
    """What a parent is told of the reading of a reader."""

    database: Database

    async def overview(
        self, principal: Account, account_id: AccountId
    ) -> ReadingOverview | Rejected[ReaderRejection]:
        async with self.database.begin() as work:
            reader = await reader_asked_about(work, principal, account_id)
            if isinstance(reader, Rejected):
                return reader
            history = await history_of(work, reader)
            # This prepares every handed-in reading session, which the two below need.
            days = await days_read_of(work, history)
            streak = last_streak(await history.streak_days(work))
            return ReadingOverview(days, streak, await book_read_last(work, history))

    async def statistics(
        self, principal: Account, account_id: AccountId
    ) -> ReadingOverTime | Rejected[ReaderRejection]:
        async with self.database.begin() as work:
            reader = await reader_asked_about(work, principal, account_id)
            if isinstance(reader, Rejected):
                return reader
            history = await history_of(work, reader)
            sessions = await sessions_over_time(work, history, MOST_SESSIONS_OVER_TIME)
            told = {each.book for each in sessions}
            books = await work.books.list_of(reader.id)
            return ReadingOverTime(
                sessions, {book.id: book.title for book in books if book.id in told}
            )

    async def reading_sessions(
        self,
        principal: Account,
        account_id: AccountId,
        page: int = 1,
        book: BookId | None = None,
    ) -> ReadingSessionsPage | Rejected[ReaderRejection]:
        """Those of the reader, also of one book, the newest first. Pages count from 1."""
        if page < 1:
            raise ValueError("a page of reading sessions counts from 1")
        async with self.database.begin() as work:
            reader = await reader_asked_about(work, principal, account_id)
            if isinstance(reader, Rejected):
                return reader
            history = await history_of(work, reader)
            found = sorted(
                (
                    each
                    for each in (*history.sessions, *history.unfinished)
                    if book is None or each.book == book
                ),
                key=lambda each: (each.started_at, each.id),
                reverse=True,
            )
            end = page * READING_SESSIONS_A_PAGE
            shown = found[end - READING_SESSIONS_A_PAGE : end]
            shown_ids = {each.id for each in shown}
            await history.prepare(work, [each for each in history.sessions if each.id in shown_ids])
            # A reading session of a book that is not among them is a broken invariant (BOOK-019).
            books = {each.id: each for each in await work.books.list_of(reader.id)}
            listed = [
                ReadingSessionOfReader(
                    each.id,
                    books[each.book],
                    day_of_session(each),
                    each.started_at,
                    isinstance(each, Completed | CompletedWithoutSummary),
                    await listed_statistics(work, history, each),
                )
                for each in shown
            ]
            return ReadingSessionsPage(tuple(listed), more=len(found) > end)

    async def books(
        self, principal: Account, account_id: AccountId
    ) -> Sequence[BookOfReader] | Rejected[ReaderRejection]:
        """The books of the reader, the one read last first."""
        async with self.database.begin() as work:
            reader = await reader_asked_about(work, principal, account_id)
            if isinstance(reader, Rejected):
                return reader
            return await books_told(work, await history_of(work, reader))
