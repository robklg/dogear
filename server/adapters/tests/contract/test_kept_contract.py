"""What every implementation of the storage of kept photos and raw answers does."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest

from dogear_adapters.fakes import MemoryDatabase
from dogear_adapters.postgres.storage import PostgresDatabase
from dogear_application.ports import (
    Database,
    DictionaryEntry,
    Forgotten,
    KeptAnswer,
    KeptOfSession,
    KeptPhoto,
    ListedPhoto,
    LookedUp,
    PasswordHash,
    RawAnswer,
    ToldToModel,
)
from dogear_domain.accounts import Account, AccountName
from dogear_domain.books import Book, BookTitle
from dogear_domain.identifiers import AccountId, BookId, ReadingSessionId, ScanId
from dogear_domain.language import Language
from dogear_domain.photo import Photo
from dogear_domain.reading import Reading

NOW = datetime(2026, 3, 14, 16, 0, tzinfo=UTC)
SECOND = timedelta(seconds=1)
ACCOUNT = Account(id=AccountId(UUID(int=1)), name=AccountName("Bookworm"), role="reader")
BOOK = Book(
    id=BookId(UUID(int=2)), title=BookTitle("The Fox"), language=Language("en"), page_count=None
)
SESSION = ReadingSessionId(UUID(int=3))
NEXT = ReadingSessionId(UUID(int=4))
SCAN = ScanId(UUID(int=11))
SECOND_SCAN = ScanId(UUID(int=12))
OTHER_SCAN = ScanId(UUID(int=13))
# Bytes of every value, U+0000 included.
CONTENT = b"\xff\xd8\xff" + bytes(range(256))
RAW = RawAnswer(
    text='{"pages": []} and a line\n', stop_reason="end_turn", model="m", instructions="v"
)


def photo(
    scan: ScanId = SCAN, session: ReadingSessionId = SESSION, at: datetime = NOW
) -> KeptPhoto:
    return KeptPhoto(scan, session, Photo(CONTENT, "image/jpeg"), at)


def about_photo(
    number: int,
    scan: ScanId = SCAN,
    session: ReadingSessionId = SESSION,
    at: datetime = NOW,
    raw: RawAnswer = RAW,
) -> KeptAnswer:
    return KeptAnswer(UUID(int=number), session, scan, "page_reading", raw, at)


def about_assessment(
    number: int,
    session: ReadingSessionId = SESSION,
    at: datetime = NOW,
    oldest: int | None = 11,
) -> KeptAnswer:
    told = ToldToModel(Language("nl"), 9, oldest)
    return KeptAnswer(UUID(int=number), session, None, "assessment", RAW, at, told)


async def store_sessions(database: Database) -> None:
    async with database.begin() as work:
        assert await work.accounts.add(ACCOUNT, PasswordHash("a hash"))
        await work.books.add(BOOK, NOW, ACCOUNT.id)
        for session in (SESSION, NEXT):
            assert await work.reading_sessions.add(Reading(session, ACCOUNT.id, BOOK.id, NOW))


async def keep(database: Database, *photos: KeptPhoto | KeptAnswer) -> None:
    async with database.begin() as work:
        for each in photos:
            if isinstance(each, KeptPhoto):
                await work.kept.add_photo(each)
            else:
                await work.kept.add_answers([each])


async def of(database: Database, session: ReadingSessionId = SESSION) -> KeptOfSession:
    async with database.begin() as work:
        return await work.kept.of_session(session)


async def identifiers(database: Database, session: ReadingSessionId = SESSION) -> list[int]:
    return [answer.id.int for answer in (await of(database, session)).answers]


async def scans(database: Database, session: ReadingSessionId = SESSION) -> list[ScanId]:
    return [each.scan for each in (await of(database, session)).photos]


async def keep_and_fail(database: Database) -> None:
    async with database.begin() as work:
        await work.kept.add_photo(photo())
        await work.kept.add_answers([about_photo(21)])
        raise RuntimeError


class KeptContract:
    """The tests. A subclass supplies the ``database`` fixture."""

    @pytest.mark.requirement("PRIV-006")
    async def test_a_kept_photo_comes_back_byte_for_byte_and_a_repeat_changes_nothing(
        self, database: Database
    ) -> None:
        await store_sessions(database)
        await keep(database, photo(), photo(at=NOW + SECOND))

        async with database.begin() as work:
            assert await work.kept.photo(SCAN) == photo()
            assert await work.kept.photo(SECOND_SCAN) is None
        assert await of(database) == KeptOfSession([ListedPhoto(SCAN, "image/jpeg", NOW)], [])

    @pytest.mark.requirement("PRIV-006")
    async def test_answers_come_back_in_the_order_of_their_moments_with_what_was_told(
        self, database: Database
    ) -> None:
        await store_sessions(database)
        first = about_photo(21)
        without_oldest = about_assessment(22, at=NOW + SECOND, oldest=None)
        with_oldest = about_assessment(20, at=NOW + 2 * SECOND)
        await keep(database, photo(), with_oldest, without_oldest, first)

        assert (await of(database)).answers == [first, without_oldest, with_oldest]
        assert (await of(database, NEXT)) == KeptOfSession([], [])
        async with database.begin() as work:
            assert await work.kept.sessions() == [SESSION]

    @pytest.mark.requirement("PRIV-008")
    async def test_an_answer_about_a_photo_that_is_not_kept_is_not_stored(
        self, database: Database
    ) -> None:
        await store_sessions(database)
        await keep(database, photo(), about_photo(21, scan=SECOND_SCAN))
        await keep(database, about_photo(22, session=NEXT))

        assert (await identifiers(database), await identifiers(database, NEXT)) == ([], [])

    @pytest.mark.requirement("PRIV-006")
    async def test_what_the_dictionary_answered_comes_back_with_the_answer(
        self, database: Database
    ) -> None:
        await store_sessions(database)
        entry = DictionaryEntry("# A small piece.", ("https://example.org/1",))
        looked_up = (LookedUp("Morsel", entry), LookedUp("quondam", None))
        with_entries = replace(
            about_assessment(21), told=ToldToModel(Language("nl"), 9, 11, looked_up)
        )
        none_answered = replace(
            about_assessment(22, at=NOW + SECOND), told=ToldToModel(Language("nl"), 9, 11, ())
        )
        no_lookup = about_assessment(23, at=NOW + 2 * SECOND)
        await keep(database, with_entries, none_answered, no_lookup)

        answers = (await of(database)).answers

        assert answers == [with_entries, none_answered, no_lookup]
        assert [each.told.dictionary for each in answers if each.told is not None] == [
            looked_up,
            (),
            None,
        ]

    async def test_a_character_that_the_database_does_not_store_is_left_out(
        self, database: Database
    ) -> None:
        await store_sessions(database)
        raw = RawAnswer(text="a\0b", stop_reason="end_turn", model="m", instructions="v")
        await keep(database, photo(), about_photo(21, raw=raw))

        (answer,) = (await of(database)).answers
        assert answer.raw.text == "ab"

    @pytest.mark.requirement("PRIV-008")
    async def test_a_forgotten_photo_takes_its_answers_and_those_about_the_assessment(
        self, database: Database
    ) -> None:
        await store_sessions(database)
        await keep(database, photo(), photo(SECOND_SCAN), photo(OTHER_SCAN, NEXT))
        await keep(database, about_photo(21), about_photo(22, scan=SECOND_SCAN))
        await keep(database, about_assessment(23), about_assessment(24, NEXT))

        async with database.begin() as work:
            # A photo of another reading session stays.
            await work.kept.forget_photo(SESSION, OTHER_SCAN)
        assert await scans(database, NEXT) == [OTHER_SCAN]
        async with database.begin() as work:
            await work.kept.forget_photo(SESSION, SCAN)

        assert await scans(database) == [SECOND_SCAN]
        assert await identifiers(database) == [22]
        assert await identifiers(database, NEXT) == [24]

    @pytest.mark.requirement("PRIV-007")
    async def test_what_was_kept_up_to_a_moment_goes(self, database: Database) -> None:
        await store_sessions(database)
        later = NOW + SECOND
        await keep(database, photo(), photo(SECOND_SCAN, at=later))
        await keep(database, about_photo(21, at=later), about_photo(22, SECOND_SCAN, at=later))
        await keep(database, about_assessment(23), about_assessment(24, at=later))

        async with database.begin() as work:
            assert await work.kept.forget_before(NOW - SECOND) == Forgotten(0, 0)
            assert await work.kept.forget_before(NOW) == Forgotten(photos=1, answers=2)

        assert await scans(database) == [SECOND_SCAN]
        assert await identifiers(database) == [22, 24]

    @pytest.mark.requirement("PRIV-007")
    async def test_all_that_was_kept_goes(self, database: Database) -> None:
        await store_sessions(database)
        await keep(database, photo(), photo(OTHER_SCAN, NEXT), about_photo(21))
        await keep(database, about_assessment(22))

        async with database.begin() as work:
            assert await work.kept.forget_all() == Forgotten(photos=2, answers=2)
            assert await work.kept.sessions() == []

    @pytest.mark.requirement("PRIV-008")
    async def test_a_discarded_reading_session_takes_what_was_kept_of_it(
        self, database: Database
    ) -> None:
        await store_sessions(database)
        await keep(database, photo(), about_photo(21), about_assessment(22))
        await keep(database, photo(OTHER_SCAN, NEXT))

        async with database.begin() as work:
            await work.reading_sessions.discard(SESSION)

        async with database.begin() as work:
            assert await work.kept.sessions() == [NEXT]
            assert await work.kept.photo(SCAN) is None

    @pytest.mark.requirement("DUR-001")
    async def test_a_unit_of_work_that_fails_keeps_nothing(self, database: Database) -> None:
        await store_sessions(database)

        with pytest.raises(RuntimeError):
            await keep_and_fail(database)

        assert await of(database) == KeptOfSession([], [])


class TestMemoryKept(KeptContract):
    @pytest.fixture
    def database(self) -> Database:
        return MemoryDatabase()


class TestPostgresKept(KeptContract):
    @pytest.fixture
    def database(self, postgres: PostgresDatabase) -> Database:
        return postgres
