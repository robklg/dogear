"""What every implementation of the storage of story notes does."""

from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest

from dogear_adapters.fakes import MemoryDatabase
from dogear_adapters.postgres.storage import PostgresDatabase
from dogear_application.ports import Database, PasswordHash, PendingStoryNotes
from dogear_domain.accounts import Account, AccountName
from dogear_domain.books import Book, BookTitle
from dogear_domain.identifiers import AccountId, BookId, ReadingSessionId
from dogear_domain.language import Language
from dogear_domain.reading import (
    CharacterNote,
    EventNote,
    OpenQuestionNote,
    Reading,
    StoryNote,
    StoryNoteSet,
)

NOW = datetime(2026, 3, 14, 16, 0, tzinfo=UTC)
MINUTE = timedelta(minutes=1)
ACCOUNT = Account(id=AccountId(UUID(int=1)), name=AccountName("Bookworm"), role="reader")
BOOK = Book(
    id=BookId(UUID(int=2)), title=BookTitle("The Fox"), language=Language("en"), page_count=None
)
SESSION = ReadingSessionId(UUID(int=3))
NEXT = ReadingSessionId(UUID(int=4))
CHANGE = UUID(int=11)
LATER_CHANGE = UUID(int=12)
NOTES = StoryNoteSet(
    session=SESSION,
    model="a-writer",
    instructions="story-notes-1",
    notes=(
        StoryNote(EventNote("The fox waits", "", "waits"), quoted=True, page=12),
        StoryNote(CharacterNote("The fox", "is hungry", "hungry"), quoted=True, page=None),
        StoryNote(OpenQuestionNote("Will it sing?", "sing"), quoted=False, page=None),
    ),
)
NO_NOTES = StoryNoteSet(session=SESSION, model="another", instructions="story-notes-2", notes=())


async def store_sessions(database: Database, *sessions: ReadingSessionId) -> None:
    async with database.begin() as work:
        assert await work.accounts.add(ACCOUNT, PasswordHash("a hash"))
        await work.books.add(BOOK, NOW, ACCOUNT.id)
        for session in sessions:
            assert await work.reading_sessions.add(Reading(session, ACCOUNT.id, BOOK.id, NOW))


async def claimed(database: Database, at: datetime) -> PendingStoryNotes | None:
    async with database.begin() as work:
        return await work.story_notes.claim(at)


async def held(database: Database) -> list[StoryNoteSet]:
    async with database.begin() as work:
        return list(await work.story_notes.of_book(ACCOUNT.id, BOOK.id))


class StoryNoteContract:
    """The tests. A subclass supplies the ``database`` fixture."""

    @pytest.mark.requirement("FOLLOW-001")
    async def test_pending_notes_are_claimed_once_they_are_due(self, database: Database) -> None:
        await store_sessions(database, SESSION)
        async with database.begin() as work:
            await work.story_notes.mark(SESSION, CHANGE, NOW)

        assert await claimed(database, NOW - MINUTE) is None
        assert await claimed(database, NOW) == PendingStoryNotes(SESSION, CHANGE, 0)

    async def test_a_postponed_attempt_is_counted_and_a_new_change_starts_over(
        self, database: Database
    ) -> None:
        await store_sessions(database, SESSION)
        async with database.begin() as work:
            await work.story_notes.mark(SESSION, CHANGE, NOW)
        async with database.begin() as work:
            pending = await work.story_notes.claim(NOW)
            assert pending is not None
            await work.story_notes.postpone(pending, NOW + 5 * MINUTE)

        assert await claimed(database, NOW + 4 * MINUTE) is None
        assert await claimed(database, NOW + 5 * MINUTE) == PendingStoryNotes(SESSION, CHANGE, 1)

        async with database.begin() as work:
            await work.story_notes.mark(SESSION, LATER_CHANGE, NOW)

        assert await claimed(database, NOW) == PendingStoryNotes(SESSION, LATER_CHANGE, 0)

    async def test_a_second_claimer_skips_notes_that_are_held(self, database: Database) -> None:
        await store_sessions(database, SESSION, NEXT)
        async with database.begin() as work:
            await work.story_notes.mark(SESSION, CHANGE, NOW)
            await work.story_notes.mark(NEXT, CHANGE, NOW + MINUTE)

        if isinstance(database, MemoryDatabase):
            pytest.skip("the fake runs one unit of work at a time")
        async with database.begin() as holder, database.begin() as other:
            first = await holder.story_notes.claim(NOW + MINUTE)
            second = await other.story_notes.claim(NOW + MINUTE)

        assert first is not None
        assert second is not None
        assert {first.session, second.session} == {SESSION, NEXT}

    @pytest.mark.requirement("FOLLOW-011")
    async def test_notes_are_read_back_and_replaced(self, database: Database) -> None:
        await store_sessions(database, SESSION)
        async with database.begin() as work:
            await work.story_notes.mark(SESSION, CHANGE, NOW)
        pending = PendingStoryNotes(SESSION, CHANGE, 0)

        async with database.begin() as work:
            assert await work.story_notes.record(pending, NOTES, is_done=False)

        assert await held(database) == [NOTES]
        assert await claimed(database, NOW) == pending

        async with database.begin() as work:
            assert await work.story_notes.record(pending, NO_NOTES, is_done=True)

        assert await held(database) == [NO_NOTES]
        assert await claimed(database, NOW + 60 * MINUTE) is None

    @pytest.mark.requirement("FOLLOW-004")
    async def test_an_answer_for_old_photos_stores_and_removes_nothing(
        self, database: Database
    ) -> None:
        await store_sessions(database, SESSION)
        async with database.begin() as work:
            await work.story_notes.mark(SESSION, LATER_CHANGE, NOW)
        old = PendingStoryNotes(SESSION, CHANGE, 0)

        async with database.begin() as work:
            assert not await work.story_notes.record(old, NOTES, is_done=True)
            assert not await work.story_notes.remove(old)

        assert await held(database) == []
        assert await claimed(database, NOW) is not None

    @pytest.mark.requirement("FOLLOW-005")
    async def test_removed_notes_are_gone_with_the_pending_work(self, database: Database) -> None:
        await store_sessions(database, SESSION)
        pending = PendingStoryNotes(SESSION, CHANGE, 0)
        async with database.begin() as work:
            await work.story_notes.mark(SESSION, CHANGE, NOW)
            assert await work.story_notes.record(pending, NOTES, is_done=False)

        async with database.begin() as work:
            assert await work.story_notes.remove(pending)

        assert await held(database) == []
        assert await claimed(database, NOW) is None

    @pytest.mark.requirement("SES-007")
    async def test_a_discard_deletes_the_notes_of_its_session_only(
        self, database: Database
    ) -> None:
        await store_sessions(database, SESSION, NEXT)
        others = StoryNoteSet(NEXT, "a-writer", "story-notes-1", NOTES.notes)
        async with database.begin() as work:
            for notes in (NOTES, others):
                await work.story_notes.mark(notes.session, CHANGE, NOW)
                pending = PendingStoryNotes(notes.session, CHANGE, 0)
                assert await work.story_notes.record(pending, notes, is_done=False)

        async with database.begin() as work:
            await work.reading_sessions.discard(SESSION)

        assert await held(database) == [others]
        assert await claimed(database, NOW) == PendingStoryNotes(NEXT, CHANGE, 0)


class TestMemoryStoryNotes(StoryNoteContract):
    @pytest.fixture
    def database(self) -> Database:
        return MemoryDatabase()


class TestPostgresStoryNotes(StoryNoteContract):
    @pytest.fixture
    def database(self, postgres: PostgresDatabase) -> Database:
        return postgres
