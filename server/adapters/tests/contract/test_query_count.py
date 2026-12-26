"""The number of queries of a use case that reads every reading session of an account."""

from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from uuid import UUID

import pytest
from sqlalchemy import Engine, event

from dogear_adapters.postgres.storage import PostgresDatabase
from dogear_application.ports import PasswordHash
from dogear_application.rewards import RewardUseCases
from dogear_domain.accounts import Account, AccountName
from dogear_domain.books import Book, BookTitle, PageCount
from dogear_domain.identifiers import AccountId, BookId, ReadingSessionId, ScanId
from dogear_domain.language import Language
from dogear_domain.reading import (
    AwaitingSummary,
    CompletedWithoutSummary,
    Page,
    PageDigest,
    PageText,
    Reading,
    Scan,
)

NOW = datetime(2026, 3, 14, 16, 0, tzinfo=UTC)
ACCOUNT = Account(id=AccountId(UUID(int=1)), name=AccountName("Bookworm"), role="reader")
BOOK = Book(
    id=BookId(UUID(int=2)),
    title=BookTitle("The Fox and the Crow"),
    language=Language("en"),
    page_count=PageCount(48),
)


async def store(database: PostgresDatabase, numbers: range) -> None:
    """Handed-in reading sessions of 20 minutes, two on each day, each with a photo of a page."""
    async with database.begin() as work:
        for number in numbers:
            session = ReadingSessionId(UUID(int=100 + number))
            day = date(2026, 1, 1) + timedelta(days=number // 2)
            start = NOW + timedelta(hours=number)
            stop = start + timedelta(minutes=20)
            reading = Reading(session, ACCOUNT.id, BOOK.id, start, day=day)
            assert await work.reading_sessions.add(reading)
            awaiting = AwaitingSummary(session, ACCOUNT.id, BOOK.id, start, stop, day=day)
            await work.reading_sessions.record_stop(awaiting)
            completed = CompletedWithoutSummary(
                session, ACCOUNT.id, BOOK.id, start, stop, completed_at=stop, day=day
            )
            await work.reading_sessions.record_completion(completed)
            await work.assessments.enqueue(session, stop)
            page = Page(
                number=12,
                words=250,
                digest=PageDigest(f"{number:064}"),
                text=PageText("A fox."),
                framing="whole",
                legibility="clear",
            )
            scan = Scan(
                ScanId(UUID(int=1000 + number)), session, stop, stop, stop, "model-p", (page,)
            )
            assert await work.pages.add(replace(scan, handed_in_at=stop))


async def queries_of_the_balance(database: PostgresDatabase) -> tuple[int, int]:
    """The queries that the balance takes, and the balance."""
    statements: list[str] = []

    def record(_connection: object, _cursor: object, statement: str, *_: object) -> None:
        statements.append(statement)

    event.listen(Engine, "before_cursor_execute", record)
    try:
        points = await RewardUseCases(database).balance(ACCOUNT)
    finally:
        event.remove(Engine, "before_cursor_execute", record)
    return len(statements), points


@pytest.mark.requirement("SCORE-005")
async def test_the_balance_takes_as_many_queries_for_thirty_reading_sessions_as_for_three(
    postgres: PostgresDatabase,
) -> None:
    async with postgres.begin() as work:
        assert await work.accounts.add(ACCOUNT, PasswordHash("a hash"))
        await work.books.add(BOOK, NOW, ACCOUNT.id)
    await store(postgres, range(3))
    few, points_of_few = await queries_of_the_balance(postgres)

    await store(postgres, range(3, 30))
    many, points_of_many = await queries_of_the_balance(postgres)

    assert 0 < points_of_few < points_of_many
    assert few == many
