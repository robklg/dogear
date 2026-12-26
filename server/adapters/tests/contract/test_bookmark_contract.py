"""What every implementation of the storage behind bookmarks and retellings does."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest

from dogear_adapters.fakes import MemoryDatabase
from dogear_adapters.postgres.storage import PostgresDatabase
from dogear_application.ports import Database, PasswordHash, PendingStoryNotes
from dogear_domain.accounts import Account, AccountName
from dogear_domain.books import Book, BookTitle
from dogear_domain.identifiers import AccountId, BookId, ReadingSessionId, ScanId
from dogear_domain.language import Language
from dogear_domain.reading import (
    AwaitingSummary,
    CompletedWithoutSummary,
    EventNote,
    FinishedBook,
    OpenQuestionNote,
    Page,
    PageDigest,
    PageText,
    Reading,
    Retelling,
    Scan,
    StoryNote,
    StoryNoteSet,
)

NOW = datetime(2026, 3, 14, 16, 0, tzinfo=UTC)
MINUTE = timedelta(minutes=1)
ACCOUNT = Account(id=AccountId(UUID(int=1)), name=AccountName("Bookworm"), role="reader")
OTHER = Account(id=AccountId(UUID(int=9)), name=AccountName("Owl"), role="reader")
BOOK = Book(
    id=BookId(UUID(int=2)), title=BookTitle("The Fox"), language=Language("en"), page_count=None
)
SESSION = ReadingSessionId(UUID(int=3))
UNFINISHED = ReadingSessionId(UUID(int=4))
OF_OTHER = ReadingSessionId(UUID(int=5))
CHANGE = UUID(int=11)
NOTES = StoryNoteSet(
    session=SESSION,
    model="a-writer",
    instructions="story-notes-1",
    notes=(StoryNote(EventNote("The fox waits", "", "waits"), quoted=True, page=12),),
)
DUTCH = Retelling(Language("nl"), "De vos wacht.", "a-model", "retelling-1")
ENGLISH = Retelling(Language("en"), "The fox waits.", "a-model", "retelling-1")


def handed_in(session: ReadingSessionId, reader: AccountId) -> CompletedWithoutSummary:
    return CompletedWithoutSummary(
        id=session,
        reader=reader,
        book=BOOK.id,
        started_at=NOW,
        stopped_at=NOW + 20 * MINUTE,
        completed_at=NOW + 25 * MINUTE,
    )


SCAN = Scan(
    id=ScanId(UUID(int=7)),
    session=SESSION,
    stopped_at=NOW + 20 * MINUTE,
    handed_in_at=None,
    taken_at=NOW + 21 * MINUTE,
    model="a-reader",
    pages=(
        Page(
            number=12,
            words=2,
            digest=PageDigest("a" * 64),
            text=PageText("A fox."),
            framing="whole",
            legibility="clear",
        ),
    ),
)


async def store(database: Database) -> None:
    """One handed-in and one unfinished reading session, and one of another reader."""
    async with database.begin() as work:
        for account in (ACCOUNT, OTHER):
            assert await work.accounts.add(account, PasswordHash("a hash"))
        await work.books.add(BOOK, NOW, ACCOUNT.id)
        owners = {SESSION: ACCOUNT, UNFINISHED: ACCOUNT, OF_OTHER: OTHER}
        for session, owner in owners.items():
            assert await work.reading_sessions.add(Reading(session, owner.id, BOOK.id, NOW))
        for session in (SESSION, OF_OTHER):
            whole = handed_in(session, owners[session].id)
            stopped = AwaitingSummary(session, whole.reader, BOOK.id, NOW, whole.stopped_at)
            await work.reading_sessions.record_stop(stopped)
            await work.reading_sessions.record_completion(whole)


async def write_notes(database: Database, notes: StoryNoteSet = NOTES) -> PendingStoryNotes:
    pending = PendingStoryNotes(SESSION, CHANGE, 0)
    async with database.begin() as work:
        await work.story_notes.mark(SESSION, CHANGE, NOW)
    async with database.begin() as work:
        assert await work.story_notes.record(pending, notes, is_done=True)
    return pending


async def told(database: Database) -> list[Retelling | None]:
    async with database.begin() as work:
        return [
            await work.retellings.of(SESSION, language)
            for language in (Language("nl"), Language("en"))
        ]


class BookmarkContract:
    """The tests. A subclass supplies the ``database`` fixture."""

    @pytest.mark.requirement("SES-009")
    async def test_the_handed_in_reading_sessions_of_one_reader(self, database: Database) -> None:
        await store(database)

        async with database.begin() as work:
            found = await work.reading_sessions.handed_in(ACCOUNT.id)

        assert list(found) == [handed_in(SESSION, ACCOUNT.id)]

    @pytest.mark.requirement("SES-009")
    async def test_every_finish_and_the_scans_of_reading_sessions(self, database: Database) -> None:
        await store(database)
        finished = FinishedBook(ACCOUNT.id, BOOK.id, NOW)
        async with database.begin() as work:
            await work.pages.finish(finished)
            await work.pages.finish(FinishedBook(OTHER.id, BOOK.id, NOW))
            assert await work.pages.add(SCAN)

        async with database.begin() as work:
            assert list(await work.pages.all_finishes(ACCOUNT.id)) == [finished]
            assert list(await work.pages.of_sessions([SESSION, OF_OTHER])) == [SCAN]
            assert list(await work.pages.of_sessions([OF_OTHER])) == []
            assert list(await work.pages.of_sessions([])) == []

    @pytest.mark.requirement("RETELL-002")
    async def test_notes_are_none_pending_or_settled(self, database: Database) -> None:
        await store(database)
        sessions = [SESSION, OF_OTHER]
        async with database.begin() as work:
            assert await work.story_notes.settled(SESSION) is None
            assert await work.story_notes.retellable(sessions) == set()
            await work.story_notes.mark(SESSION, CHANGE, NOW)

        async with database.begin() as work:
            assert await work.story_notes.settled(SESSION) == "pending"
            assert await work.story_notes.retellable(sessions) == {SESSION}

        _ = await write_notes(database)

        async with database.begin() as work:
            assert await work.story_notes.settled(SESSION) == NOTES
            assert await work.story_notes.retellable(sessions) == {SESSION}
            assert await work.story_notes.retellable([]) == set()

        question = StoryNote(OpenQuestionNote("Why?", "waits"), quoted=True, page=12)
        _ = await write_notes(database, replace(NOTES, notes=(question,)))

        async with database.begin() as work:
            assert await work.story_notes.retellable(sessions) == set()

    @pytest.mark.requirement("RETELL-001")
    async def test_the_first_retelling_of_a_language_is_kept(self, database: Database) -> None:
        await store(database)
        _ = await write_notes(database)
        assert await told(database) == [None, None]

        async with database.begin() as work:
            await work.retellings.add(SESSION, DUTCH)
            await work.retellings.add(SESSION, ENGLISH)
        async with database.begin() as work:
            await work.retellings.add(
                SESSION, Retelling(DUTCH.language, "Another.", "b", "retelling-2")
            )

        assert await told(database) == [DUTCH, ENGLISH]

    @pytest.mark.requirement("RETELL-002")
    @pytest.mark.parametrize("change", ["replaced", "removed"])
    async def test_new_and_removed_notes_remove_the_retellings(
        self, change: str, database: Database
    ) -> None:
        await store(database)
        pending = await write_notes(database)
        async with database.begin() as work:
            await work.retellings.add(SESSION, DUTCH)
            await work.story_notes.mark(SESSION, CHANGE, NOW)

        async with database.begin() as work:
            if change == "replaced":
                assert await work.story_notes.record(pending, NOTES, is_done=True)
            else:
                assert await work.story_notes.remove(pending)

        assert await told(database) == [None, None]


class TestMemoryBookmarks(BookmarkContract):
    @pytest.fixture
    def database(self) -> Database:
        return MemoryDatabase()


class TestPostgresBookmarks(BookmarkContract):
    @pytest.fixture
    def database(self, postgres: PostgresDatabase) -> Database:
        return postgres
