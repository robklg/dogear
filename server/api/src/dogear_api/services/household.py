"""What a parent is told of the reading of a reader."""

from dataclasses import dataclass
from typing import override
from uuid import UUID

from fastapi.responses import Response

from dogear_api import models
from dogear_api.server import HTTPResult
from dogear_api.server.services import HouseholdService
from dogear_api.services.books import book_model
from dogear_api.services.problems import refused
from dogear_api.services.reading import (
    LAST_PAGE,
    day_read_model,
    session_model,
    session_statistics_model,
    statistic_models,
    streak_model,
    unknown_word_model,
)
from dogear_application.reading import HouseholdReadingSessionUseCases, RecordedReadingSession
from dogear_application.statistics import (
    BookOfReader,
    BookReadLast,
    HouseholdReadingUseCases,
    ReadingSessionOfReader,
)
from dogear_domain.accounts import Account
from dogear_domain.identifiers import AccountId, BookId, ReadingSessionId
from dogear_domain.rejection import Rejected


def book_read_last_model(found: BookReadLast) -> models.BookReadLast:
    """A field without a value is left out of the answer, as the HTTP contract says."""
    model = models.BookReadLast(book=book_model(found.book), finished=found.finished)
    if found.last_page is not None:
        model.lastPage = found.last_page
    return model


def recorded_reading_session_model(found: RecordedReadingSession) -> models.ReadingSession:
    """What the reader gets of it, with what only a parent is told."""
    model = session_model(found.view)
    model.book = book_model(found.book)
    model.day = found.day
    if found.words is not None:
        model.unknownWords = [unknown_word_model(word) for word in found.words]
    return model


def reading_session_of_reader_model(
    found: ReadingSessionOfReader,
) -> models.ReadingSessionOfReader:
    return models.ReadingSessionOfReader(
        id=found.id,
        book=book_model(found.book),
        day=found.day,
        startedAt=found.started_at,
        handedIn=found.handed_in,
        statistics=statistic_models(found.statistics),
    )


def book_of_reader_model(found: BookOfReader) -> models.BookOfReader:
    """A field without a value is left out of the answer, as the HTTP contract says."""
    model = models.BookOfReader(
        book=book_model(found.book),
        statistics=statistic_models(found.statistics),
        figures=statistic_models(found.figures),
        usualFigures=statistic_models(found.usual_figures),
    )
    if found.last_page is not None:
        model.lastPage = found.last_page
    if found.finished_at is not None:
        model.finishedAt = found.finished_at
    return model


@dataclass(frozen=True, slots=True)
class Household(HouseholdService[Account]):
    use_cases: HouseholdReadingUseCases
    reading_sessions: HouseholdReadingSessionUseCases

    @override
    async def get_reading_session_of_reader(
        self, *, principal: Account, accountId: UUID, readingSessionId: UUID
    ) -> (
        models.ReadingSession
        | HTTPResult[models.ReadingSession | models.Problem | models.Fault]
        | Response
    ):
        found = await self.reading_sessions.of_reader(
            principal, AccountId(accountId), ReadingSessionId(readingSessionId)
        )
        if isinstance(found, Rejected):
            return refused(found.code)
        return recorded_reading_session_model(found)

    @override
    async def get_reading_of_reader(
        self, *, principal: Account, accountId: UUID
    ) -> (
        models.ReadingOverview
        | HTTPResult[models.ReadingOverview | models.Problem | models.Fault]
        | Response
    ):
        found = await self.use_cases.overview(principal, AccountId(accountId))
        if isinstance(found, Rejected):
            return refused(found.code)
        model = models.ReadingOverview(days=[day_read_model(each) for each in found.days])
        if found.streak is not None:
            model.streak = streak_model(found.streak)
        if found.book_read_last is not None:
            model.bookReadLast = book_read_last_model(found.book_read_last)
        return model

    @override
    async def get_statistics_of_reader(
        self, *, principal: Account, accountId: UUID
    ) -> (
        models.StatisticsOverTime
        | HTTPResult[models.StatisticsOverTime | models.Problem | models.Fault]
        | Response
    ):
        found = await self.use_cases.statistics(principal, AccountId(accountId))
        if isinstance(found, Rejected):
            return refused(found.code)
        return models.StatisticsOverTime(
            readingSessions=[session_statistics_model(each) for each in found.sessions],
            bookTitles=[
                models.TitleOfBook(bookId=book, title=title) for book, title in found.titles.items()
            ],
        )

    @override
    async def list_reading_sessions_of_reader(
        self, *, principal: Account, accountId: UUID, page: int | None, book: UUID | None
    ) -> (
        models.ReadingSessionsOfReader
        | HTTPResult[models.ReadingSessionsOfReader | models.Problem | models.Fault]
        | Response
    ):
        # The server code checks the lower bound of the contract, and not that of its int32.
        if page is not None and page > LAST_PAGE:
            return refused("request_malformed")
        found = await self.use_cases.reading_sessions(
            principal, AccountId(accountId), page or 1, None if book is None else BookId(book)
        )
        if isinstance(found, Rejected):
            return refused(found.code)
        return models.ReadingSessionsOfReader(
            readingSessions=[
                reading_session_of_reader_model(each) for each in found.reading_sessions
            ],
            more=found.more,
        )

    @override
    async def list_books_of_reader(
        self, *, principal: Account, accountId: UUID
    ) -> (
        models.BooksOfReader
        | HTTPResult[models.BooksOfReader | models.Problem | models.Fault]
        | Response
    ):
        found = await self.use_cases.books(principal, AccountId(accountId))
        if isinstance(found, Rejected):
            return refused(found.code)
        return models.BooksOfReader(books=[book_of_reader_model(each) for each in found])
