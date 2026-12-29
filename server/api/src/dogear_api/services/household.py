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
from dogear_api.services.reading import day_read_model, session_statistics_model, streak_model
from dogear_application.statistics import BookReadLast, HouseholdReadingUseCases
from dogear_domain.accounts import Account
from dogear_domain.identifiers import AccountId
from dogear_domain.rejection import Rejected


def book_read_last_model(found: BookReadLast) -> models.BookReadLast:
    """A field without a value is left out of the answer, as the HTTP contract says."""
    model = models.BookReadLast(book=book_model(found.book), finished=found.finished)
    if found.last_page is not None:
        model.lastPage = found.last_page
    return model


@dataclass(frozen=True, slots=True)
class Household(HouseholdService[Account]):
    use_cases: HouseholdReadingUseCases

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
