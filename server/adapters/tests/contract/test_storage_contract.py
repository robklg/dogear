"""What every implementation of the storage ports does.

The same tests run on the in-memory fake and on PostgreSQL, so a use case
tested on the fake behaves the same on the real database.
"""

import asyncio
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest

from dogear_adapters.fakes import MemoryDatabase
from dogear_adapters.postgres.storage import PostgresDatabase
from dogear_application.ports import (
    Credential,
    Database,
    PasswordHash,
    PendingAssessment,
    TokenDigest,
)
from dogear_domain.accounts import ROLES, Account, AccountName, Role
from dogear_domain.assessment import Assessment, ModelId, Origin, RubricVersion, Score
from dogear_domain.books import Author, Book, BookTitle, Cover, PageCount
from dogear_domain.identifiers import (
    AccountId,
    AssessmentId,
    BookId,
    ReadingSessionId,
    SummaryId,
)
from dogear_domain.language import Language
from dogear_domain.reading import (
    AwaitingSummary,
    Completed,
    Reading,
    ReadingSession,
    Summary,
    SummaryText,
)

NOW = datetime(2026, 3, 14, 16, 0, tzinfo=UTC)
MINUTE = timedelta(minutes=1)
# A read that waits for a held row waits until the holder ends, so it never ends in this time.
WAIT_FOR_A_READ = 5
ACCOUNT = Account(id=AccountId(UUID(int=1)), name=AccountName("Bookworm"), role="reader")
HASH = PasswordHash("a hash")
DIGEST = TokenDigest(b"\x01\x02")
BOOK = Book(
    id=BookId(UUID(int=2)),
    title=BookTitle("The Fox and the Crow"),
    language=Language("en"),
    page_count=PageCount(48),
)
OTHER_BOOK = Book(
    id=BookId(UUID(int=1)),
    title=BookTitle("De vos en de raaf"),
    language=Language("nl"),
    page_count=None,
)
AUTHORED = Book(
    id=BookId(UUID(int=6)),
    title=BookTitle("The Fox and the Crow"),
    language=Language("en"),
    page_count=PageCount(48),
    author=Author("Aesop"),
)
COVER = Cover(b"\xff\xd8\xff\xe0 a picture of a fox")
READING = Reading(id=ReadingSessionId(UUID(int=3)), reader=ACCOUNT.id, book=BOOK.id, started_at=NOW)
AWAITING = AwaitingSummary(
    id=READING.id, reader=ACCOUNT.id, book=BOOK.id, started_at=NOW, stopped_at=NOW + 20 * MINUTE
)
SUMMARY = Summary(
    id=SummaryId(UUID(int=4)),
    text=SummaryText("A fox outwits a crow."),
    written_at=NOW + 25 * MINUTE,
)
COMPLETED = Completed(
    id=READING.id,
    reader=ACCOUNT.id,
    book=BOOK.id,
    started_at=NOW,
    stopped_at=AWAITING.stopped_at,
    summary=SUMMARY,
)
ASSESSMENT = Assessment(
    id=AssessmentId(UUID(int=5)),
    summary=SUMMARY.id,
    score=Score(70),
    origin=Origin(model=ModelId("model-a"), rubric=RubricVersion("summary-1")),
    assessed_at=NOW + 26 * MINUTE,
)


async def store_completed_session(database: Database) -> None:
    async with database.begin() as work:
        assert await work.accounts.add(ACCOUNT, HASH)
        await work.books.add(BOOK, NOW)
        assert await work.reading_sessions.add(READING)
        await work.reading_sessions.record_stop(AWAITING)
        await work.reading_sessions.record_summary(COMPLETED)


class StorageContract:
    """The tests. A subclass supplies the ``database`` fixture."""

    async def test_a_database_that_answers_is_reachable(self, database: Database) -> None:
        assert await database.reachable()

    async def test_an_account_is_found_by_its_name_in_any_case(self, database: Database) -> None:
        async with database.begin() as work:
            added = await work.accounts.add(ACCOUNT, HASH)

        async with database.begin() as work:
            found = await work.accounts.credential_by_name(AccountName("BOOKWORM"))
            missing = await work.accounts.credential_by_name(AccountName("Nobody"))

        assert added
        assert (found, missing) == (Credential(ACCOUNT, HASH), None)

    @pytest.mark.parametrize("role", ROLES)
    async def test_an_account_keeps_its_role(self, database: Database, role: Role) -> None:
        account = replace(ACCOUNT, role=role)
        async with database.begin() as work:
            added = await work.accounts.add(account, HASH)

        async with database.begin() as work:
            found = await work.accounts.credential_by_name(account.name)

        assert added
        assert found == Credential(account, HASH)

    async def test_a_name_that_differs_in_case_only_is_taken(self, database: Database) -> None:
        twin = Account(id=AccountId(UUID(int=9)), name=AccountName("bookworm"), role="parent")
        async with database.begin() as work:
            _ = await work.accounts.add(ACCOUNT, HASH)

        async with database.begin() as work:
            added = await work.accounts.add(twin, PasswordHash("another hash"))
            found = await work.accounts.credential_by_name(AccountName("bookworm"))

        assert not added
        assert found == Credential(ACCOUNT, HASH)

    async def test_a_sign_in_gives_its_account_until_it_expires_or_ends(
        self, database: Database
    ) -> None:
        expires_at = NOW + timedelta(days=90)
        async with database.begin() as work:
            _ = await work.accounts.add(ACCOUNT, HASH)
            await work.accounts.record_sign_in(DIGEST, ACCOUNT.id, expires_at)

        async with database.begin() as work:
            before = await work.accounts.account_by_sign_in(DIGEST, expires_at - MINUTE)
            at_expiry = await work.accounts.account_by_sign_in(DIGEST, expires_at)
            unknown = await work.accounts.account_by_sign_in(TokenDigest(b"\x09"), NOW)
            await work.accounts.end_sign_in(DIGEST)
            ended = await work.accounts.account_by_sign_in(DIGEST, NOW)

        assert (before, at_expiry, unknown, ended) == (ACCOUNT, None, None, None)

    async def test_books_are_listed_in_the_order_in_which_they_were_added(
        self, database: Database
    ) -> None:
        async with database.begin() as work:
            await work.books.add(BOOK, NOW)
            await work.books.add(OTHER_BOOK, NOW + MINUTE)

        async with database.begin() as work:
            listed = await work.books.list_all()
            found = await work.books.get(OTHER_BOOK.id)
            missing = await work.books.get(BookId(UUID(int=99)))

        assert list(listed) == [BOOK, OTHER_BOOK]
        assert (found, missing) == (OTHER_BOOK, None)

    async def test_a_reading_session_is_read_back_in_each_of_its_states(
        self, database: Database
    ) -> None:
        async with database.begin() as work:
            _ = await work.accounts.add(ACCOUNT, HASH)
            await work.books.add(BOOK, NOW)
            added = await work.reading_sessions.add(READING)
            reading = await work.reading_sessions.get(READING.id)
            await work.reading_sessions.record_stop(AWAITING)
            awaiting = await work.reading_sessions.get(READING.id)
            await work.reading_sessions.record_summary(COMPLETED)

        async with database.begin() as work:
            completed = await work.reading_sessions.get(READING.id)
            missing = await work.reading_sessions.get(ReadingSessionId(UUID(int=99)))

        assert added
        assert (reading, awaiting, completed, missing) == (READING, AWAITING, COMPLETED, None)

    @pytest.mark.requirement("SES-003")
    async def test_a_read_of_a_reading_session_waits_for_no_unit_of_work_that_holds_it(
        self, database: Database
    ) -> None:
        async def read_while_held() -> tuple[ReadingSession | None, ReadingSession | None]:
            async with database.begin() as holder, database.begin() as reader:
                held = await holder.reading_sessions.get(READING.id)
                async with asyncio.timeout(WAIT_FOR_A_READ):
                    return held, await reader.reading_sessions.read(READING.id)

        async with database.begin() as work:
            _ = await work.accounts.add(ACCOUNT, HASH)
            await work.books.add(BOOK, NOW)
            _ = await work.reading_sessions.add(READING)
        reading = await read_while_held()
        async with database.begin() as work:
            await work.reading_sessions.record_stop(AWAITING)
        awaiting = await read_while_held()
        async with database.begin() as work:
            await work.reading_sessions.record_summary(COMPLETED)
        completed = await read_while_held()
        async with database.begin() as work:
            missing = await work.reading_sessions.read(ReadingSessionId(UUID(int=99)))

        assert reading == (READING, READING)
        assert awaiting == (AWAITING, AWAITING)
        assert completed == (COMPLETED, COMPLETED)
        assert missing is None

    async def test_an_identifier_in_use_keeps_its_reading_session(self, database: Database) -> None:
        other = Reading(id=READING.id, reader=ACCOUNT.id, book=BOOK.id, started_at=NOW + MINUTE)
        async with database.begin() as work:
            _ = await work.accounts.add(ACCOUNT, HASH)
            await work.books.add(BOOK, NOW)
            _ = await work.reading_sessions.add(READING)

        async with database.begin() as work:
            added = await work.reading_sessions.add(other)
            stored = await work.reading_sessions.get(READING.id)

        assert not added
        assert stored == READING

    async def test_a_pending_assessment_is_claimed_once_it_is_due(self, database: Database) -> None:
        await store_completed_session(database)
        async with database.begin() as work:
            await work.assessments.enqueue(SUMMARY.id, NOW)

        async with database.begin() as work:
            too_early = await work.assessments.claim(NOW - MINUTE)
            due = await work.assessments.claim(NOW)

        assert too_early is None
        assert due == PendingAssessment(summary=SUMMARY.id, text=SUMMARY.text, attempts=0)

    @pytest.mark.requirement("ASM-003")
    async def test_a_postponed_assessment_waits_and_counts_the_attempt(
        self, database: Database
    ) -> None:
        await store_completed_session(database)
        async with database.begin() as work:
            await work.assessments.enqueue(SUMMARY.id, NOW)
            pending = await work.assessments.claim(NOW)
            assert pending is not None
            await work.assessments.postpone(pending, NOW + 5 * MINUTE)

        async with database.begin() as work:
            too_early = await work.assessments.claim(NOW + 4 * MINUTE)
            due = await work.assessments.claim(NOW + 5 * MINUTE)

        assert too_early is None
        assert due == PendingAssessment(summary=SUMMARY.id, text=SUMMARY.text, attempts=1)

    @pytest.mark.requirement("ASM-001")
    async def test_a_recorded_assessment_is_stored_and_no_longer_pending(
        self, database: Database
    ) -> None:
        await store_completed_session(database)
        async with database.begin() as work:
            await work.assessments.enqueue(SUMMARY.id, NOW)
            before = await work.assessments.by_summary(SUMMARY.id)
            await work.assessments.record(ASSESSMENT)

        async with database.begin() as work:
            stored = await work.assessments.by_summary(SUMMARY.id)
            pending = await work.assessments.claim(NOW + timedelta(days=1))

        assert (before, stored, pending) == (None, ASSESSMENT, None)

    @pytest.mark.requirement("DUR-001")
    async def test_a_unit_of_work_that_fails_stores_nothing(self, database: Database) -> None:
        async def fail_after_a_write() -> None:
            async with database.begin() as work:
                await work.books.add(BOOK, NOW)
                raise RuntimeError("the unit of work fails")

        with pytest.raises(RuntimeError, match="the unit of work fails"):
            await fail_after_a_write()

        async with database.begin() as work:
            assert list(await work.books.list_all()) == []

    @pytest.mark.requirement("BOOK-005")
    async def test_a_book_keeps_its_author_and_its_cover(self, database: Database) -> None:
        async with database.begin() as work:
            await work.books.add(BOOK, NOW)
            await work.books.add(AUTHORED, NOW + MINUTE, COVER)

        async with database.begin() as work:
            listed = await work.books.list_all()
            found = await work.books.get(AUTHORED.id)
            cover = await work.books.cover(AUTHORED.id)
            none = await work.books.cover(BOOK.id)
            unknown = await work.books.cover(BookId(UUID(int=99)))

        assert list(listed) == [BOOK, replace(AUTHORED, has_cover=True)]
        assert found == replace(AUTHORED, has_cover=True)
        assert (cover, none, unknown) == (COVER, None, None)

    @pytest.mark.requirement("DUR-001")
    @pytest.mark.requirement("BOOK-005")
    async def test_a_unit_of_work_that_fails_stores_neither_book_nor_cover(
        self, database: Database
    ) -> None:
        async def fail_after_a_write() -> None:
            async with database.begin() as work:
                await work.books.add(AUTHORED, NOW, COVER)
                raise RuntimeError("the unit of work fails")

        with pytest.raises(RuntimeError, match="the unit of work fails"):
            await fail_after_a_write()

        async with database.begin() as work:
            assert list(await work.books.list_all()) == []
            assert await work.books.cover(AUTHORED.id) is None


class TestMemoryStorage(StorageContract):
    @pytest.fixture
    def database(self) -> Database:
        return MemoryDatabase()


class TestPostgresStorage(StorageContract):
    @pytest.fixture
    def database(self, postgres: PostgresDatabase) -> Database:
        return postgres
