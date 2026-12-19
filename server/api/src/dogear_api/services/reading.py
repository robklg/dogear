"""Reading sessions, their summaries and assessments."""

from dataclasses import dataclass
from typing import assert_never, override
from uuid import UUID

from fastapi.responses import Response

from dogear_api import models
from dogear_api.server import HTTPResult
from dogear_api.server.services import ReadingService
from dogear_api.services.problems import ProblemCode, refused
from dogear_application.reading import ReadingSessionView, ReadingUseCases
from dogear_domain.accounts import Account
from dogear_domain.identifiers import BookId, ReadingSessionId
from dogear_domain.reading import AwaitingSummary, Completed, Reading
from dogear_domain.rejection import Rejected

type Answer = models.ReadingSession | HTTPResult[models.ReadingSession | models.Problem] | Response


def session_model(view: ReadingSessionView) -> models.ReadingSession:
    """A field without a value is left out of the answer, as the HTTP contract says."""
    session = view.session
    match session:
        case Reading():
            return models.ReadingSession(
                id=session.id, bookId=session.book, state="reading", startedAt=session.started_at
            )
        case AwaitingSummary():
            return models.ReadingSession(
                id=session.id,
                bookId=session.book,
                state="awaiting_summary",
                startedAt=session.started_at,
                stoppedAt=session.stopped_at,
            )
        case Completed():
            summary = models.Summary(
                text=session.summary.text, writtenAt=session.summary.written_at
            )
            completed = models.ReadingSession(
                id=session.id,
                bookId=session.book,
                state="completed",
                startedAt=session.started_at,
                stoppedAt=session.stopped_at,
                summary=summary,
            )
            if view.assessment is not None:
                completed.assessment = models.Assessment(score=view.assessment.score)
            return completed
        case _:
            assert_never(session)


def answer(result: ReadingSessionView | Rejected[ProblemCode]) -> Answer:
    if isinstance(result, Rejected):
        return refused(result.code)
    return session_model(result)


@dataclass(frozen=True, slots=True)
class ReadingSessions(ReadingService[Account]):
    use_cases: ReadingUseCases

    @override
    async def start_reading_session(
        self, *, principal: Account, readingSessionId: UUID, body: models.ReadingStart
    ) -> Answer:
        return answer(
            await self.use_cases.start(
                principal.id,
                ReadingSessionId(readingSessionId),
                BookId(body.bookId),
                body.startedAt,
            )
        )

    @override
    async def get_reading_session(self, *, principal: Account, readingSessionId: UUID) -> Answer:
        return answer(await self.use_cases.get(principal.id, ReadingSessionId(readingSessionId)))

    @override
    async def stop_reading(
        self, *, principal: Account, readingSessionId: UUID, body: models.ReadingStop
    ) -> Answer:
        return answer(
            await self.use_cases.stop(
                principal.id, ReadingSessionId(readingSessionId), body.stoppedAt
            )
        )

    @override
    async def submit_summary(
        self, *, principal: Account, readingSessionId: UUID, body: models.NewSummary
    ) -> Answer:
        return answer(
            await self.use_cases.submit_summary(
                principal.id, ReadingSessionId(readingSessionId), body.text, body.writtenAt
            )
        )
