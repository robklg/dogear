"""Recording reading sessions: the start, the stop and the summary.

The device of the reader records each moment and repeats a request until it
is confirmed. Every use case therefore answers a repeat with the recorded
state, and stores a fact once.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from dogear_application.ports import Clock, Database, Identifiers, UnitOfWork
from dogear_domain.assessment import Assessment
from dogear_domain.identifiers import AccountId, BookId, ReadingSessionId, SummaryId
from dogear_domain.reading import (
    Completed,
    ReadingSession,
    StopRejection,
    SummaryRejection,
    complete_with_summary,
    start_reading,
    stop_reading,
)
from dogear_domain.rejection import Rejected

type Unknown = Literal["reading_session_unknown"]
type StartRejection = Literal["book_unknown", "reading_session_conflict"]


@dataclass(frozen=True, slots=True)
class ReadingSessionView:
    """A reading session with the assessment of its summary, once there is one."""

    session: ReadingSession
    assessment: Assessment | None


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


async def view_of(work: UnitOfWork, session: ReadingSession) -> ReadingSessionView:
    if isinstance(session, Completed):
        assessment = await work.assessments.by_summary(session.summary.id)
        return ReadingSessionView(session, assessment)
    return ReadingSessionView(session, assessment=None)


@dataclass(frozen=True, slots=True)
class ReadingUseCases:
    database: Database
    identifiers: Identifiers
    clock: Clock

    async def start(
        self, reader: AccountId, session_id: ReadingSessionId, book: BookId, at: datetime
    ) -> ReadingSessionView | Rejected[StartRejection]:
        started = start_reading(session_id, reader, book, at)
        async with self.database.begin() as work:
            if await work.books.get(book) is None:
                return Rejected("book_unknown")
            if await work.reading_sessions.add(started):
                return ReadingSessionView(started, assessment=None)
            recorded = await work.reading_sessions.get(session_id)
            if recorded is None or (recorded.reader, recorded.book, recorded.started_at) != (
                reader,
                book,
                at,
            ):
                return Rejected("reading_session_conflict")
            return await view_of(work, recorded)

    async def get(
        self, reader: AccountId, session_id: ReadingSessionId
    ) -> ReadingSessionView | Rejected[Unknown]:
        async with self.database.begin() as work:
            session = owned(await work.reading_sessions.read(session_id), reader)
            if isinstance(session, Rejected):
                return session
            return await view_of(work, session)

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
            if stopped != session:
                await work.reading_sessions.record_stop(stopped)
            return ReadingSessionView(stopped, assessment=None)

    async def submit_summary(
        self, reader: AccountId, session_id: ReadingSessionId, text: str, at: datetime
    ) -> ReadingSessionView | Rejected[SummaryRejection | Unknown]:
        async with self.database.begin() as work:
            session = await owned_session(work, reader, session_id)
            if isinstance(session, Rejected):
                return session
            completed = complete_with_summary(session, SummaryId(self.identifiers.new()), text, at)
            if isinstance(completed, Rejected):
                return completed
            if completed != session:
                # The summary and its pending assessment are stored together or not at all.
                await work.reading_sessions.record_summary(completed)
                await work.assessments.enqueue(completed.summary.id, self.clock.now())
            return await view_of(work, completed)
