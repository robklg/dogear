"""What every implementation of the storage does about whose book a book is."""

from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
from sqlalchemy import insert

from dogear_adapters.fakes import MemoryDatabase
from dogear_adapters.postgres.schema import account_books, owner_account, owner_book
from dogear_adapters.postgres.storage import PostgresDatabase
from dogear_application.ports import Database, PasswordHash
from dogear_domain.accounts import Account, AccountName
from dogear_domain.assessment import Answer, Assessment, ModelId, Origin, Question, RubricVersion
from dogear_domain.books import Book, BookTitle, Cover
from dogear_domain.identifiers import (
    AccountId,
    AssessmentId,
    BookId,
    QuestionId,
    ReadingSessionId,
    ScanId,
    SummaryId,
)
from dogear_domain.language import Language
from dogear_domain.reading import (
    AwaitingSummary,
    Completed,
    FinishedBook,
    Reading,
    Scan,
    StatedReadingTime,
    Summary,
    SummaryText,
)

NOW = datetime(2026, 3, 14, 16, 0, tzinfo=UTC)
LATER = NOW + timedelta(minutes=20)
READER = AccountId(UUID(int=1))
OTHER = AccountId(UUID(int=9))
BOOK = BookId(UUID(int=2))
SECOND = BookId(UUID(int=12))
SESSION = ReadingSessionId(UUID(int=3))
QUESTION = QuestionId(UUID(int=4))
PICTURE = Cover(b"\xff\xd8\xff\xe0 a picture of a fox")

type Share = Callable[[BookId, AccountId], Awaitable[None]]


def book(identifier: BookId) -> Book:
    return Book(id=identifier, title=BookTitle("The Fox"), language=Language("en"), page_count=None)


class OwnershipContract:
    @pytest.fixture
    async def stored(self, database: Database) -> Database:
        async with database.begin() as work:
            for account, name in ((READER, "Bookworm"), (OTHER, "Owl")):
                new = Account(id=account, name=AccountName(name), role="reader")
                _ = await work.accounts.add(new, PasswordHash("a hash"))
            await work.books.add(book(BOOK), NOW, READER, PICTURE)
            await work.books.add(book(SECOND), LATER, OTHER)
        return database

    async def test_a_book_belongs_to_the_account_that_added_it(self, stored: Database) -> None:
        async with stored.begin() as work:
            of_reader = [each.id for each in await work.books.list_of(READER)]
            seen = (
                await work.books.is_seen(BOOK, READER, every_book=False),
                await work.books.is_seen(BOOK, OTHER, every_book=False),
                await work.books.is_seen(BOOK, OTHER, every_book=True),
                await work.books.is_seen(BookId(UUID(int=99)), OTHER, every_book=True),
            )
            every = [each.id for each in await work.books.list_all()]

        assert (of_reader, seen, every) == ([BOOK], (True, False, True, False), [BOOK, SECOND])

    async def test_a_shared_book_is_a_book_of_each_account_and_stays_that_of_the_other(
        self, stored: Database, share: Share
    ) -> None:
        await share(BOOK, OTHER)
        async with stored.begin() as work:
            shared = (
                [each.id for each in await work.books.list_of(READER)],
                [each.id for each in await work.books.list_of(OTHER)],
            )
        async with stored.begin() as work:
            await work.books.unlink(BOOK, READER)
        async with stored.begin() as work:
            after = (
                [each.id for each in await work.books.list_of(READER)],
                [each.id for each in await work.books.list_of(OTHER)],
                await work.books.has_owner(BOOK),
            )

        assert shared == ([BOOK], [BOOK, SECOND])
        assert after == ([], [BOOK, SECOND], True)

    async def test_a_removed_book_leaves_nothing(self, stored: Database) -> None:
        async with stored.begin() as work:
            await work.pages.finish(FinishedBook(reader=READER, book=BOOK, finished_at=NOW))
        async with stored.begin() as work:
            await work.books.hold(BOOK)
            await work.books.unlink(BOOK, READER)
            owned = await work.books.has_owner(BOOK)
            await work.pages.remove_finishes(BOOK, None)
            await work.books.remove(BOOK)
        async with stored.begin() as work:
            left = (await work.books.get(BOOK), await work.books.cover(BOOK))
            finishes = list(await work.pages.all_finishes(READER))

        assert (owned, left, finishes) == (False, (None, None), [])

    async def test_a_discard_removes_all_that_followed_a_hand_in(self, stored: Database) -> None:
        reading = Reading(id=SESSION, reader=READER, book=BOOK, started_at=NOW)
        stopped = AwaitingSummary(SESSION, READER, BOOK, NOW, stopped_at=LATER)
        summary = Summary(SummaryId(UUID(int=5)), SummaryText("A fox."), LATER)
        question = Question(QUESTION, "Who?", ("Fox", "Crow", "Owl"), 0, "A fox.", None)
        origin = Origin(model=ModelId("a-model"), rubric=RubricVersion("rubric-1"))
        assessment = Assessment(
            id=AssessmentId(UUID(int=6)),
            session=SESSION,
            findings=(),
            questions=(question,),
            origin=origin,
            assessed_at=LATER,
        )
        scan = Scan(
            id=ScanId(UUID(int=7)),
            session=SESSION,
            stopped_at=LATER,
            handed_in_at=None,
            taken_at=LATER,
            model="a-reader",
            pages=(),
        )
        async with stored.begin() as work:
            _ = await work.reading_sessions.add(reading)
            await work.reading_sessions.record_stop(stopped)
            completed = Completed(SESSION, READER, BOOK, NOW, stopped_at=LATER, summary=summary)
            await work.reading_sessions.record_summary(completed)
            await work.reading_sessions.record_reading_time(StatedReadingTime(SESSION, 5, LATER))
            _ = await work.pages.add(scan)
            await work.assessments.record(assessment)
            await work.assessments.add_answer(Answer(QUESTION, 0, LATER))
        async with stored.begin() as work:
            held = list(await work.reading_sessions.hold_of_book(BOOK))
            await work.reading_sessions.discard(SESSION)
        async with stored.begin() as work:
            # Removing the book fails where a row still names one of its reading sessions.
            await work.books.remove(BOOK)
            gone = (
                await work.reading_sessions.read(SESSION),
                await work.assessments.of_session(SESSION),
                list(await work.assessments.answers(SESSION)),
                list(await work.reading_sessions.reading_times([SESSION])),
            )

        assert held == [(SESSION, READER)]
        assert gone == (None, None, [], [])


class TestMemoryOwnership(OwnershipContract):
    @pytest.fixture
    def database(self) -> MemoryDatabase:
        return MemoryDatabase()

    @pytest.fixture
    def share(self, database: MemoryDatabase) -> Share:
        async def shared(book: BookId, account: AccountId) -> None:
            database.link(book, account)

        return shared


class TestPostgresOwnership(OwnershipContract):
    @pytest.fixture
    def database(self, postgres: PostgresDatabase) -> PostgresDatabase:
        return postgres

    @pytest.fixture
    def share(self, database: PostgresDatabase) -> Share:
        # No use case gives a book to a second account. A migration did.
        async def shared(book: BookId, account: AccountId) -> None:
            async with database.engine.begin() as connection:
                _ = await connection.execute(
                    insert(account_books).values({owner_account: account, owner_book: book})
                )

        return shared
