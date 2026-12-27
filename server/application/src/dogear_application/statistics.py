"""The statistics that an account is shown of what it read."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Literal

from dogear_application.ports import Database, UnitOfWork
from dogear_application.quiz import ReaderHistory, history_of, quiz_of
from dogear_derived.reading import (
    book_starts,
    finished_book_sessions,
    pages_read,
    read_count,
    since_last_finish,
)
from dogear_derived.score import right_inferential_share, understanding, understanding_held
from dogear_derived.speed import measured_speed
from dogear_derived.statistics import (
    DayRead,
    Statistic,
    Statistics,
    as_statistics,
    days_read,
    minutes_of_days,
    of_reading_session,
    of_session,
    total,
)
from dogear_derived.words import Learned, WordKey, learned_at, learned_of, learned_up_to
from dogear_domain.accounts import Account, sees_every_book
from dogear_domain.identifiers import AccountId, BookId
from dogear_domain.language import Language
from dogear_domain.reading import HandedInReadingSession
from dogear_domain.rejection import Rejected
from dogear_domain.words import RecordedWord

# The newest reading sessions that are told over time. It holds more than a year of daily reading.
MOST_SESSIONS_OVER_TIME = 1000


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
    read = await history.read_of(work, session)
    facts = history.facts[session.id]
    understood = understanding(facts.assessment, facts.answers)
    speed = measured_speed(
        read, history.account.birth_date, understood=understanding_held(understood)
    )
    share = right_inferential_share(facts.assessment, facts.answers)
    return SessionOverTime(
        book=session.book,
        # One that was recorded without a day is at most a date off, and its week is not empty.
        day=session.started_at.astimezone(UTC).date() if session.day is None else session.day,
        language=history.languages[session.book],
        starts_book=starts_book,
        statistics=of_reading_session(
            time.counted,
            speed,
            understood,
            share,
            learned_up_to(learned, history.languages[session.book], session.id, session.started_at),
        ),
    )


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
            every = sees_every_book(principal)
            if not await work.books.is_seen(book_id, principal.id, every_book=every):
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
            history = await history_of(work, principal)
            # Of all of them, so the oldest one that is told is not taken as a start of its book.
            starts = book_starts(history.sessions, await work.pages.all_finishes(principal.id))
            await history.prepare(work, history.sessions)
            newest = sorted(history.sessions, key=lambda each: (each.started_at, each.id))[-most:]
            learned = (await words_of(work, principal.id)).learned
            return [
                await statistics_over_time(
                    work, history, each, starts_book=each.id in starts, learned=learned
                )
                for each in newest
            ]

    async def days_over_time(self, principal: Account) -> Sequence[DayRead]:
        """The newest days read of the account, also of reading sessions not handed in."""
        async with self.database.begin() as work:
            history = await history_of(work, principal)
            await history.prepare(work, history.sessions)
            read = [
                (each, await history.streak_time(work, each))
                for each in (*history.sessions, *history.unfinished)
            ]
        return minutes_of_days(read)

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
