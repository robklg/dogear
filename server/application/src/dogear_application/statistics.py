"""The statistics that an account is shown of what it read."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime
from typing import Literal

from dogear_application.ports import Clock, Database, UnitOfWork
from dogear_application.quiz import ReaderHistory, history_of, quiz_of
from dogear_derived.reading import (
    finished_book_sessions,
    pages_read,
    read_count,
    since_last_finish,
)
from dogear_derived.statistics import Statistic, Statistics, as_statistics, of_session, total
from dogear_domain.accounts import Account, sees_every_book
from dogear_domain.identifiers import BookId
from dogear_domain.reading import HandedInReadingSession, Scan
from dogear_domain.rejection import Rejected


async def statistics_of(
    work: UnitOfWork,
    history: ReaderHistory,
    session: HandedInReadingSession,
    scans: Sequence[Scan],
    today: date,
) -> Statistics:
    """The statistics of one reading session, with `scans` holding every scan of it."""
    quiz = await quiz_of(work, history, session, scans, today)
    return of_session(quiz.counted_time, read_count(scans, session.id).pages, quiz.score)


async def statistics_together(
    work: UnitOfWork,
    history: ReaderHistory,
    sessions: Sequence[HandedInReadingSession],
    scans: Sequence[Scan],
    today: date,
) -> Sequence[Statistic]:
    """The statistics of reading sessions of one book, with `scans` holding every scan of them."""
    each = [
        await statistics_of(
            work,
            history,
            session,
            [scan for scan in scans if scan.session == session.id],
            today,
        )
        for session in sessions
    ]
    selected = [session.id for session in sessions]
    return as_statistics(total(each, pages_read(scans, selected)))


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
    clock: Clock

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
            scans = await work.pages.of_sessions([session.id for session in sessions])
            today = self.clock.now().date()
            return await statistics_together(work, history, sessions, scans, today)

    async def finished_books(self, principal: Account) -> Sequence[FinishedBookView]:
        """The finished books of the account, the one finished last first."""
        async with self.database.begin() as work:
            history = await history_of(work, principal)
            found = finished_book_sessions(
                history.sessions, await work.pages.all_finishes(principal.id)
            )
            scans = await work.pages.of_sessions(
                [session.id for each in found for session in each.sessions]
            )
            today = self.clock.now().date()
            views: list[FinishedBookView] = []
            for each in found:
                statistics = (
                    await statistics_together(work, history, each.sessions, scans, today)
                    if each.sessions
                    else ()
                )
                views.append(FinishedBookView(each.book, each.finished_at, statistics))
        return views
