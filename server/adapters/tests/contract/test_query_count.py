"""The number of queries of a use case that reads every reading session of an account."""

from collections.abc import Awaitable, Callable, Sequence
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from functools import partial
from uuid import UUID

import pytest
from sqlalchemy import Engine, event

from dogear_adapters.postgres.storage import PostgresDatabase
from dogear_application.bookmarks import BookmarkUseCases
from dogear_application.ports import PasswordHash, RetellerRejection
from dogear_application.rewards import RewardUseCases
from dogear_application.statistics import StatisticsUseCases
from dogear_derived.streak import Streak
from dogear_domain.accounts import Account, AccountName
from dogear_domain.books import Book, BookTitle, PageCount
from dogear_domain.identifiers import AccountId, BookId, ReadingSessionId, ScanId
from dogear_domain.language import Language
from dogear_domain.reading import (
    AwaitingSummary,
    CompletedWithoutSummary,
    NoteContent,
    Page,
    PageDigest,
    PageText,
    Reading,
    Retelling,
    Scan,
)
from dogear_domain.rejection import Rejected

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


class NoReteller:
    """Listing bookmarks writes no retelling."""

    async def retell(
        self, language: Language, notes: Sequence[NoteContent]
    ) -> Retelling | Rejected[RetellerRejection]:
        raise AssertionError(language, notes)


async def queries_of[Found](use_case: Callable[[], Awaitable[Found]]) -> tuple[int, Found]:
    """The queries that a use case takes, and what it answers."""
    statements: list[str] = []

    def record(_connection: object, _cursor: object, statement: str, *_: object) -> None:
        statements.append(statement)

    event.listen(Engine, "before_cursor_execute", record)
    try:
        found = await use_case()
    finally:
        event.remove(Engine, "before_cursor_execute", record)
    return len(statements), found


@pytest.mark.requirement("STREAK-001")
async def test_the_standing_takes_as_many_queries_for_thirty_reading_sessions_as_for_three(
    postgres: PostgresDatabase,
) -> None:
    async with postgres.begin() as work:
        assert await work.accounts.add(ACCOUNT, PasswordHash("a hash"))
    standing = partial(RewardUseCases(postgres).standing, ACCOUNT)
    book = await add_book(postgres, 0)
    for number in range(3):
        await read_on_a_day(postgres, book, number)
    few, of_few = await queries_of(standing)

    for number in range(3, 30):
        await read_on_a_day(postgres, book, number)
    many, of_many = await queries_of(standing)

    assert of_few.streak == Streak(3, date(2026, 1, 3))
    assert of_many.streak == Streak(30, date(2026, 1, 30))
    assert few == many


async def add_book(database: PostgresDatabase, number: int) -> BookId:
    book = replace(BOOK, id=BookId(UUID(int=2000 + number)))
    async with database.begin() as work:
        await work.books.add(book, NOW, ACCOUNT.id)
    return book.id


async def read_on_a_day(database: PostgresDatabase, book: BookId, number: int) -> None:
    """The book, read for 20 minutes on the day after that of the number before.

    Its page holds words enough that ten such reading sessions tell a speed.
    """
    session = ReadingSessionId(UUID(int=3000 + number))
    day = date(2026, 1, 1) + timedelta(days=number)
    start = NOW + timedelta(days=number)
    stop = start + timedelta(minutes=20)
    page = Page(
        number=12,
        words=2000,
        digest=PageDigest(f"{number:064}"),
        text=PageText("A fox."),
        framing="whole",
        legibility="clear",
    )
    scan = Scan(ScanId(UUID(int=4000 + number)), session, stop, stop, stop, "model-p", (page,))
    async with database.begin() as work:
        reading = Reading(session, ACCOUNT.id, book, start, day=day)
        assert await work.reading_sessions.add(reading)
        awaiting = AwaitingSummary(session, ACCOUNT.id, book, start, stop, day=day)
        await work.reading_sessions.record_stop(awaiting)
        completed = CompletedWithoutSummary(
            session, ACCOUNT.id, book, start, stop, completed_at=stop, day=day
        )
        await work.reading_sessions.record_completion(completed)
        assert await work.pages.add(replace(scan, handed_in_at=stop))


@pytest.mark.requirement("STAT-004")
async def test_the_statistics_over_time_of_thirty_reading_sessions_take_as_many_queries_as_of_three(
    postgres: PostgresDatabase,
) -> None:
    async with postgres.begin() as work:
        assert await work.accounts.add(ACCOUNT, PasswordHash("a hash"))
    over_time = partial(StatisticsUseCases(postgres).over_time, ACCOUNT)
    book = await add_book(postgres, 0)
    for number in range(3):
        await read_on_a_day(postgres, book, number)
    few, of_few = await queries_of(over_time)

    for number in range(3, 30):
        await read_on_a_day(postgres, book, number)
    many, of_many = await queries_of(over_time)

    assert (len(of_few), len(of_many)) == (3, 30)
    assert few == many


@pytest.mark.requirement("SCORE-007")
async def test_the_bookmarks_of_twelve_days_in_a_row_take_as_many_queries_as_those_of_three(
    postgres: PostgresDatabase,
) -> None:
    async with postgres.begin() as work:
        assert await work.accounts.add(ACCOUNT, PasswordHash("a hash"))
    of_reader = partial(BookmarkUseCases(postgres, NoReteller()).of_reader, ACCOUNT.id)

    async def read_two_days(number: int) -> None:
        """A book of its own, so the day before a bookmark holds no bookmark."""
        book = await add_book(postgres, number)
        await read_on_a_day(postgres, book, 2 * number)
        await read_on_a_day(postgres, book, 2 * number + 1)

    for number in range(3):
        await read_two_days(number)
    few, found_few = await queries_of(of_reader)

    for number in range(3, 12):
        await read_two_days(number)
    many, found_many = await queries_of(of_reader)

    assert (len(found_few), len(found_many)) == (3, 12)
    assert few == many
