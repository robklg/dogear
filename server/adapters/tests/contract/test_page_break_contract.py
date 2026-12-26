"""What every implementation of the storage of page breaks does."""

from datetime import UTC, datetime
from uuid import UUID

import pytest

from dogear_adapters.fakes import MemoryDatabase
from dogear_adapters.postgres.storage import PostgresDatabase
from dogear_application.ports import Database, PasswordHash
from dogear_domain.accounts import Account, AccountName
from dogear_domain.books import Book, BookTitle
from dogear_domain.identifiers import AccountId, BookId, ReadingSessionId
from dogear_domain.language import Language
from dogear_domain.reading import PageBreak, PageDigest, Reading

NOW = datetime(2026, 3, 14, 16, 0, tzinfo=UTC)
ACCOUNT = Account(id=AccountId(UUID(int=1)), name=AccountName("Bookworm"), role="reader")
BOOK = Book(
    id=BookId(UUID(int=2)), title=BookTitle("The Fox"), language=Language("en"), page_count=None
)
SESSION = ReadingSessionId(UUID(int=3))
NEXT = ReadingSessionId(UUID(int=4))
ONE = PageDigest("a")
TWO = PageDigest("b")
RUNS_ON = PageBreak(ONE, TWO, "runs_on", "a-checker", "page-break-1")
BACKWARDS = PageBreak(TWO, ONE, "does_not", "a-checker", "page-break-1")
LATER = PageBreak(ONE, TWO, "unclear", "another", "page-break-2")


async def add(database: Database, session: ReadingSessionId, checked: PageBreak) -> bool:
    async with database.begin() as work:
        return await work.page_breaks.add(session, checked)


async def held(database: Database, session: ReadingSessionId) -> list[PageBreak]:
    async with database.begin() as work:
        return list(await work.page_breaks.of_session(session))


class PageBreakContract:
    """The tests. A subclass supplies the ``stored`` fixture."""

    @pytest.fixture
    async def database(self, stored: Database) -> Database:
        async with stored.begin() as work:
            assert await work.accounts.add(ACCOUNT, PasswordHash("a hash"))
            await work.books.add(BOOK, NOW, ACCOUNT.id)
            for session in (SESSION, NEXT):
                assert await work.reading_sessions.add(Reading(session, ACCOUNT.id, BOOK.id, NOW))
        return stored

    @pytest.mark.requirement("SCAN-038")
    async def test_answers_are_read_back_for_their_reading_session(
        self, database: Database
    ) -> None:
        assert await add(database, SESSION, BACKWARDS)
        assert await add(database, SESSION, RUNS_ON)

        assert await held(database, SESSION) == [RUNS_ON, BACKWARDS]
        assert await held(database, NEXT) == []

    @pytest.mark.requirement("SPEED-001")
    async def test_answers_of_several_reading_sessions_are_read_at_once(
        self, database: Database
    ) -> None:
        _ = await add(database, SESSION, BACKWARDS)
        _ = await add(database, SESSION, RUNS_ON)
        _ = await add(database, NEXT, LATER)

        async with database.begin() as work:
            both = await work.page_breaks.of_sessions([SESSION, NEXT])
            one = await work.page_breaks.of_sessions([NEXT])
            none = await work.page_breaks.of_sessions([])

        assert both == {SESSION: [RUNS_ON, BACKWARDS], NEXT: [LATER]}
        assert one == {NEXT: [LATER]}
        assert none == {}

    @pytest.mark.requirement("SCAN-038")
    async def test_the_first_answer_on_two_pages_stays(self, database: Database) -> None:
        assert await add(database, SESSION, RUNS_ON)

        assert not await add(database, SESSION, LATER)

        assert await held(database, SESSION) == [RUNS_ON]
        assert await add(database, NEXT, LATER)

    @pytest.mark.requirement("SES-007")
    async def test_a_discard_deletes_the_answers_of_its_session_only(
        self, database: Database
    ) -> None:
        _ = await add(database, SESSION, RUNS_ON)
        _ = await add(database, NEXT, LATER)

        async with database.begin() as work:
            await work.reading_sessions.discard(SESSION)

        assert await held(database, SESSION) == []
        assert await held(database, NEXT) == [LATER]


class TestMemoryPageBreaks(PageBreakContract):
    @pytest.fixture
    def stored(self) -> Database:
        return MemoryDatabase()


class TestPostgresPageBreaks(PageBreakContract):
    @pytest.fixture
    def stored(self, postgres: PostgresDatabase) -> Database:
        return postgres
