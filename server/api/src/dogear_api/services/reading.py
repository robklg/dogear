"""Reading sessions, their summaries and assessments."""

from dataclasses import dataclass
from typing import assert_never, override
from uuid import UUID

from fastapi.responses import Response

from dogear_api import models
from dogear_api.server import HTTPResult
from dogear_api.server.services import ReadingService
from dogear_api.services.photos import decoded
from dogear_api.services.problems import ProblemCode, refused
from dogear_application.bookmarks import BookmarkUseCases, BookmarkView
from dogear_application.reading import ReadingSessionView, ReadingUseCases, Retake
from dogear_domain.accounts import Account
from dogear_domain.identifiers import BookId, ReadingSessionId, ScanId
from dogear_domain.reading import (
    AwaitingSummary,
    Completed,
    CompletedWithoutSummary,
    Reading,
    Scan,
)
from dogear_domain.rejection import Rejected

type Answer = models.ReadingSession | HTTPResult[models.ReadingSession | models.Problem] | Response


def session_model(view: ReadingSessionView) -> models.ReadingSession:
    """A field without a value is left out of the answer, as the HTTP contract says."""
    model = state_model(view)
    if view.words_read is not None:
        model.wordsRead = view.words_read
    if view.pages_read is not None:
        model.pagesRead = view.pages_read
    if view.last_page is not None:
        model.lastPage = view.last_page
    if view.photos_to_retake:
        model.photosToRetake = [
            models.PhotoToRetake(scanId=photo.scan, reason=photo.reason)
            for photo in view.photos_to_retake
        ]
    if view.photos_not_used:
        model.photosNotUsed = list(view.photos_not_used)
    if view.missing_pages:
        model.missingPages = [
            models.MissingPages(after=gap.after, before=gap.before, count=gap.count)
            for gap in view.missing_pages
        ]
    if view.missing_between:
        model.missingBetweenPhotos = [
            models.MissingBetweenPhotos(afterScanId=place.after, beforeScanId=place.before)
            for place in view.missing_between
        ]
    return model


def bookmark_model(view: BookmarkView) -> models.Bookmark:
    """A field without a value is left out of the answer, as the HTTP contract says."""
    model = models.Bookmark(
        bookId=view.session.book,
        readingSessionId=view.session.id,
        startedAt=view.session.started_at,
        stoppedAt=view.session.stopped_at,
        hasStory=view.has_story,
    )
    if view.last_page is not None:
        model.lastPage = view.last_page
    if view.words_read is not None:
        model.wordsRead = view.words_read
    return model


def scan_model(scan: Scan) -> models.Scan:
    pages: list[dict[str, int]] = [
        {"words": page.words}
        if page.number is None
        else {"number": page.number, "words": page.words}
        for page in scan.pages
    ]
    return models.Scan.model_validate({"pages": pages})


def state_model(view: ReadingSessionView) -> models.ReadingSession:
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
        case CompletedWithoutSummary():
            return models.ReadingSession(
                id=session.id,
                bookId=session.book,
                state="completed",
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
    bookmarks: BookmarkUseCases

    @override
    async def list_bookmarks(self, *, principal: Account) -> models.BookmarkList:
        found = await self.bookmarks.of_reader(principal.id)
        return models.BookmarkList(bookmarks=[bookmark_model(each) for each in found])

    @override
    async def tell_again(
        self, *, principal: Account, readingSessionId: UUID, language: str
    ) -> models.Retelling | HTTPResult[models.Retelling | models.Problem] | Response:
        told = await self.bookmarks.retelling(
            principal.id, ReadingSessionId(readingSessionId), language
        )
        if isinstance(told, Rejected):
            return refused(told.code)
        if told is None:
            return models.Retelling(language=language)
        return models.Retelling(language=language, text=told.text)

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
    async def list_unfinished_reading_sessions(
        self, *, principal: Account
    ) -> models.ReadingSessionList:
        views = await self.use_cases.unfinished(principal.id)
        return models.ReadingSessionList(readingSessions=[session_model(view) for view in views])

    @override
    async def discard_reading_session(
        self, *, principal: Account, readingSessionId: UUID
    ) -> HTTPResult[models.Problem] | Response | None:
        discarded = await self.use_cases.discard(principal.id, ReadingSessionId(readingSessionId))
        if isinstance(discarded, Rejected):
            return refused(discarded.code)
        return None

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
    async def complete_without_summary(
        self, *, principal: Account, readingSessionId: UUID, body: models.Completion
    ) -> Answer:
        return answer(
            await self.use_cases.complete_without_summary(
                principal.id, ReadingSessionId(readingSessionId), body.completedAt
            )
        )

    @override
    async def scan_pages(
        self, *, principal: Account, readingSessionId: UUID, scanId: UUID, body: models.PagePhoto
    ) -> models.Scan | HTTPResult[models.Scan | models.Problem] | Response:
        content = decoded(body.photo, body.mediaType)
        if content is None:
            return refused("page_photo_malformed")
        scan_id = ScanId(scanId)
        scan = await self.use_cases.scan(
            principal.id,
            ReadingSessionId(readingSessionId),
            scan_id if body.retakeOf is None else Retake(scan_id, of=ScanId(body.retakeOf)),
            content,
            body.takenAt,
        )
        if isinstance(scan, Rejected):
            return refused(scan.code)
        return scan_model(scan)

    @override
    async def remove_scan(
        self, *, principal: Account, readingSessionId: UUID, scanId: UUID
    ) -> HTTPResult[models.Problem] | Response | None:
        removed = await self.use_cases.remove_scan(
            principal.id, ReadingSessionId(readingSessionId), ScanId(scanId)
        )
        if isinstance(removed, Rejected):
            return refused(removed.code)
        return None

    @override
    async def finish_book(
        self, *, principal: Account, bookId: UUID, body: models.BookFinished
    ) -> HTTPResult[models.Problem] | Response | None:
        finished = await self.use_cases.finish_book(principal.id, BookId(bookId), body.finishedAt)
        if isinstance(finished, Rejected):
            return refused(finished.code)
        return None

    @override
    async def submit_summary(
        self, *, principal: Account, readingSessionId: UUID, body: models.NewSummary
    ) -> Answer:
        return answer(
            await self.use_cases.submit_summary(
                principal.id, ReadingSessionId(readingSessionId), body.text, body.writtenAt
            )
        )
