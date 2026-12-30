"""What every implementation of the storage ports does.

The same tests run on the in-memory fake and on PostgreSQL, so a use case
tested on the fake behaves the same on the real database.
"""

import asyncio
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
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
from dogear_domain.accounts import ROLES, Account, AccountName, BirthDate, Role, Theme, Tier
from dogear_domain.assessment import (
    Answer,
    Assessment,
    Finding,
    ModelId,
    Origin,
    Question,
    RubricVersion,
)
from dogear_domain.books import Author, Book, BookTitle, Cover, PageCount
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
    ORIENTATIONS,
    AwaitingSummary,
    Completed,
    CompletedWithoutSummary,
    FinishedBook,
    Page,
    PageDigest,
    PageText,
    Pause,
    Reading,
    ReadingSession,
    Scan,
    StatedReadingTime,
    Summary,
    SummaryText,
)
from dogear_domain.skills import Skill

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
HANDED_IN = CompletedWithoutSummary(
    id=READING.id,
    reader=ACCOUNT.id,
    book=BOOK.id,
    started_at=NOW,
    stopped_at=AWAITING.stopped_at,
    completed_at=SUMMARY.written_at,
)
ASSESSMENT = Assessment(
    id=AssessmentId(UUID(int=5)),
    session=COMPLETED.id,
    findings=(
        Finding("misunderstanding", "The crow sang first.", "The crow flew off.", "The crow sang."),
        Finding("missing", "The cheese fell.", "", ""),
    ),
    questions=(
        Question(
            QuestionId(UUID(int=30)), "Who sang?", ("the fox", "the crow", "both"), 1, "a", 12
        ),
        Question(
            QuestionId(UUID(int=20)), "What fell?", ("cheese", "a nut", "a leaf"), 0, "b", None
        ),
    ),
    origin=Origin(model=ModelId("model-a"), rubric=RubricVersion("assessment-1")),
    assessed_at=NOW + 26 * MINUTE,
)


PAUSE = Pause(NOW + 10 * MINUTE, NOW + 15 * MINUTE, date(2026, 3, 14))

SCANNED = Scan(
    id=ScanId(UUID(int=7)),
    session=READING.id,
    stopped_at=AWAITING.stopped_at,
    handed_in_at=SUMMARY.written_at,
    taken_at=NOW + 21 * MINUTE,
    model="model-p",
    pages=(
        Page(
            number=12,
            words=2,
            digest=PageDigest("a" * 64),
            text=PageText("A fox."),
            framing="partial",
            legibility="poor",
        ),
        # A page that an earlier version stored.
        Page(
            number=None,
            words=2,
            digest=PageDigest("b" * 64),
            text=PageText("The end."),
            framing=None,
            legibility=None,
        ),
    ),
)


async def store_completed_session(database: Database) -> None:
    async with database.begin() as work:
        assert await work.accounts.add(ACCOUNT, HASH)
        await work.books.add(BOOK, NOW, ACCOUNT.id)
        assert await work.reading_sessions.add(READING)
        await work.reading_sessions.record_stop(AWAITING)
        await work.reading_sessions.record_summary(COMPLETED)


async def reads_of_the_account(database: Database) -> list[Account | None]:
    """The account as each of its four reads gives it. It needs the sign-in of ``DIGEST``."""
    async with database.begin() as work:
        credential = await work.accounts.credential_by_name(ACCOUNT.name)
        assert credential is not None
        listed = [each for each in await work.accounts.household() if each.id == ACCOUNT.id]
        return [
            credential.account,
            *listed,
            await work.accounts.account(ACCOUNT.id),
            await work.accounts.account_by_sign_in(DIGEST, NOW),
        ]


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

    @pytest.mark.requirement("ACC-005")
    async def test_book_languages_are_read_back_in_their_order(self, database: Database) -> None:
        async with database.begin() as work:
            _ = await work.accounts.add(ACCOUNT, HASH)
            await work.accounts.record_sign_in(DIGEST, ACCOUNT.id, NOW + MINUTE)
            await work.accounts.set_book_languages(ACCOUNT.id, (Language("nl"), Language("en")))

        async with database.begin() as work:
            found = await work.accounts.account_by_sign_in(DIGEST, NOW)
            credential = await work.accounts.credential_by_name(ACCOUNT.name)
            by_id = await work.accounts.account(ACCOUNT.id)

        assert found is not None
        assert credential is not None
        assert found.book_languages == ("nl", "en")
        assert credential.account.book_languages == ("nl", "en")
        assert by_id == found

    @pytest.mark.requirement("ACC-005")
    async def test_a_new_list_replaces_an_earlier_and_longer_one(self, database: Database) -> None:
        async with database.begin() as work:
            _ = await work.accounts.add(ACCOUNT, HASH)
            await work.accounts.set_book_languages(
                ACCOUNT.id, (Language("nl"), Language("en"), Language("fr"))
            )

        async with database.begin() as work:
            await work.accounts.set_book_languages(ACCOUNT.id, (Language("fr"), Language("nl")))

        async with database.begin() as work:
            found = await work.accounts.account(ACCOUNT.id)

        assert found is not None
        assert found.book_languages == ("fr", "nl")

    @pytest.mark.requirement("ACC-005")
    async def test_two_accounts_keep_separate_lists(self, database: Database) -> None:
        other = Account(id=AccountId(UUID(int=9)), name=AccountName("Anna"), role="parent")
        async with database.begin() as work:
            _ = await work.accounts.add(ACCOUNT, HASH)
            _ = await work.accounts.add(other, HASH)
            await work.accounts.set_book_languages(ACCOUNT.id, (Language("nl"),))
            await work.accounts.set_book_languages(other.id, (Language("en"), Language("de")))

        async with database.begin() as work:
            first = await work.accounts.account(ACCOUNT.id)
            second = await work.accounts.account(other.id)
            missing = await work.accounts.account(AccountId(UUID(int=77)))

        assert first is not None
        assert second is not None
        assert first.book_languages == ("nl",)
        assert second.book_languages == ("en", "de")
        assert missing is None

    @pytest.mark.requirement("ACC-007")
    async def test_the_household_is_every_account_ordered_by_name(self, database: Database) -> None:
        names = ["Zoe", "Émile", "Mia-Anne", "anna", "Mia Rose"]
        others = [
            Account(id=AccountId(UUID(int=10 + number)), name=AccountName(name), role="reader")
            for number, name in enumerate(names)
        ]
        async with database.begin() as work:
            for account in (*others, ACCOUNT):
                _ = await work.accounts.add(account, HASH)
            await work.accounts.set_book_languages(ACCOUNT.id, (Language("nl"), Language("en")))

        async with database.begin() as work:
            household = await work.accounts.household()

        # The lower-cased name in order of code points, so PostgreSQL and the fake agree.
        assert [account.name for account in household] == [
            "anna",
            "Bookworm",
            "Mia Rose",
            "Mia-Anne",
            "Zoe",
            "Émile",
        ]
        assert household[1].book_languages == ("nl", "en")
        assert household[0].book_languages == ()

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
            _ = await work.accounts.add(ACCOUNT, HASH)
            await work.books.add(BOOK, NOW, ACCOUNT.id)
            await work.books.add(OTHER_BOOK, NOW + MINUTE, ACCOUNT.id)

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
            await work.books.add(BOOK, NOW, ACCOUNT.id)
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
            await work.books.add(BOOK, NOW, ACCOUNT.id)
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
            await work.books.add(BOOK, NOW, ACCOUNT.id)
            _ = await work.reading_sessions.add(READING)

        async with database.begin() as work:
            added = await work.reading_sessions.add(other)
            stored = await work.reading_sessions.get(READING.id)

        assert not added
        assert stored == READING

    @pytest.mark.requirement("SES-006")
    async def test_the_unfinished_sessions_of_a_reader_are_listed_by_their_start(
        self, database: Database
    ) -> None:
        other = Account(id=AccountId(UUID(int=9)), name=AccountName("Anna"), role="reader")
        reads = replace(READING, id=ReadingSessionId(UUID(int=31)), started_at=NOW + 5 * MINUTE)
        waits = replace(AWAITING, id=ReadingSessionId(UUID(int=32)), started_at=NOW + MINUTE)
        of_other = replace(READING, id=ReadingSessionId(UUID(int=33)), reader=other.id)
        await store_completed_session(database)
        async with database.begin() as work:
            _ = await work.accounts.add(other, HASH)
            for started in (reads, replace(READING, id=waits.id, started_at=waits.started_at)):
                _ = await work.reading_sessions.add(started)
            _ = await work.reading_sessions.add(of_other)
            await work.reading_sessions.record_stop(waits)

        async with database.begin() as work:
            listed = await work.reading_sessions.unfinished(ACCOUNT.id)
            none = await work.reading_sessions.unfinished(AccountId(UUID(int=99)))

        assert list(listed) == [waits, reads]
        assert list(none) == []

    @pytest.mark.requirement("SES-008")
    async def test_a_reading_session_without_a_summary_is_read_back_and_is_not_unfinished(
        self, database: Database
    ) -> None:
        async with database.begin() as work:
            _ = await work.accounts.add(ACCOUNT, HASH)
            await work.books.add(BOOK, NOW, ACCOUNT.id)
            _ = await work.reading_sessions.add(READING)
            await work.reading_sessions.record_stop(AWAITING)
            await work.reading_sessions.record_completion(HANDED_IN)

        async with database.begin() as work:
            held = await work.reading_sessions.get(READING.id)
            read = await work.reading_sessions.read(READING.id)
            unfinished = await work.reading_sessions.unfinished(ACCOUNT.id)

        assert (held, read) == (HANDED_IN, HANDED_IN)
        assert list(unfinished) == []

    @pytest.mark.requirement("SES-022")
    async def test_a_summary_takes_the_place_of_a_hand_in_without_one(
        self, database: Database
    ) -> None:
        async with database.begin() as work:
            _ = await work.accounts.add(ACCOUNT, HASH)
            await work.books.add(BOOK, NOW, ACCOUNT.id)
            _ = await work.reading_sessions.add(READING)
            await work.reading_sessions.record_stop(AWAITING)
            await work.reading_sessions.record_completion(HANDED_IN)

        async with database.begin() as work:
            await work.reading_sessions.record_summary(COMPLETED)

        async with database.begin() as work:
            held = await work.reading_sessions.get(READING.id)
            read = await work.reading_sessions.read(READING.id)
            listed = await work.reading_sessions.handed_in(ACCOUNT.id)
            unfinished = await work.reading_sessions.unfinished(ACCOUNT.id)

        assert (held, read) == (COMPLETED, COMPLETED)
        assert list(listed) == [COMPLETED]
        assert list(unfinished) == []

    @pytest.mark.requirement("TIER-003")
    async def test_the_tier_settings_of_an_account_are_set_replaced_and_cleared(
        self, database: Database
    ) -> None:
        born = BirthDate(date(2017, 3, 14))
        later = BirthDate(date(2015, 1, 31))
        async with database.begin() as work:
            _ = await work.accounts.add(ACCOUNT, HASH)
            await work.accounts.record_sign_in(DIGEST, ACCOUNT.id, NOW + MINUTE)

        async def stored() -> list[Account | None]:
            async with database.begin() as work:
                credential = await work.accounts.credential_by_name(ACCOUNT.name)
                assert credential is not None
                (listed,) = await work.accounts.household()
                return [
                    credential.account,
                    listed,
                    await work.accounts.account(ACCOUNT.id),
                    await work.accounts.account_by_sign_in(DIGEST, NOW),
                ]

        settings: list[tuple[BirthDate | None, Tier | None]] = [
            (born, "navigator"),
            (later, "explorer"),
            (None, None),
        ]
        for birth_date, given in settings:
            async with database.begin() as work:
                await work.accounts.set_tier(ACCOUNT.id, birth_date, given)

            expected = replace(ACCOUNT, birth_date=birth_date, given_tier=given)
            assert await stored() == [expected] * 4

    @pytest.mark.requirement("ACC-008")
    async def test_the_app_language_of_an_account_is_set_replaced_and_cleared(
        self, database: Database
    ) -> None:
        born = BirthDate(date(2017, 3, 14))
        dutch, english = Language("nl"), Language("en")
        async with database.begin() as work:
            _ = await work.accounts.add(ACCOUNT, HASH)
            await work.accounts.record_sign_in(DIGEST, ACCOUNT.id, NOW + MINUTE)
            await work.accounts.set_book_languages(ACCOUNT.id, (english,))
            await work.accounts.set_tier(ACCOUNT.id, born, "navigator")
        kept = replace(ACCOUNT, book_languages=(english,), birth_date=born, given_tier="navigator")

        for language in (dutch, english, None):
            async with database.begin() as work:
                await work.accounts.set_app_language(ACCOUNT.id, language)

            async with database.begin() as work:
                credential = await work.accounts.credential_by_name(ACCOUNT.name)
                assert credential is not None
                (listed,) = await work.accounts.household()
                stored = [
                    credential.account,
                    listed,
                    await work.accounts.account(ACCOUNT.id),
                    await work.accounts.account_by_sign_in(DIGEST, NOW),
                ]
            assert stored == [replace(kept, app_language=language)] * 4

    @pytest.mark.requirement("ACC-009")
    async def test_the_goals_of_an_account_are_set_and_replaced(self, database: Database) -> None:
        other = Account(id=AccountId(UUID(int=9)), name=AccountName("Owl"), role="parent")
        async with database.begin() as work:
            _ = await work.accounts.add(ACCOUNT, HASH)
            _ = await work.accounts.add(other, HASH)
            await work.accounts.record_sign_in(DIGEST, ACCOUNT.id, NOW + MINUTE)
            await work.accounts.set_goals(other.id, ("vocabulary",))

        choices: list[tuple[Skill, ...]] = [("vocabulary", "reading_speed"), ("comprehension",)]
        for goals in choices:
            async with database.begin() as work:
                await work.accounts.set_goals(ACCOUNT.id, goals)

            assert await reads_of_the_account(database) == [replace(ACCOUNT, goals=goals)] * 4
        async with database.begin() as work:
            assert await work.accounts.account(other.id) == replace(other, goals=("vocabulary",))

    @pytest.mark.requirement("ACC-009")
    async def test_the_goals_survive_a_change_of_each_other_value(self, database: Database) -> None:
        born = BirthDate(date(2017, 3, 14))
        async with database.begin() as work:
            _ = await work.accounts.add(ACCOUNT, HASH)
            await work.accounts.record_sign_in(DIGEST, ACCOUNT.id, NOW + MINUTE)
            await work.accounts.set_goals(ACCOUNT.id, ("comprehension",))

        async with database.begin() as work:
            await work.accounts.set_book_languages(ACCOUNT.id, (Language("nl"),))
            await work.accounts.set_app_language(ACCOUNT.id, Language("en"))
            await work.accounts.set_tier(ACCOUNT.id, born, "navigator")
            await work.accounts.set_theme(ACCOUNT.id, "dark")

        expected = replace(
            ACCOUNT,
            book_languages=(Language("nl"),),
            app_language=Language("en"),
            birth_date=born,
            given_tier="navigator",
            goals=("comprehension",),
            theme="dark",
        )
        assert await reads_of_the_account(database) == [expected] * 4

    @pytest.mark.requirement("ACC-011")
    async def test_the_theme_of_an_account_is_set_replaced_and_cleared(
        self, database: Database
    ) -> None:
        async with database.begin() as work:
            _ = await work.accounts.add(ACCOUNT, HASH)
            await work.accounts.record_sign_in(DIGEST, ACCOUNT.id, NOW + MINUTE)
            await work.accounts.set_goals(ACCOUNT.id, ("vocabulary",))

        themes: list[Theme | None] = ["dark", "light", None]
        for theme in themes:
            async with database.begin() as work:
                await work.accounts.set_theme(ACCOUNT.id, theme)

            expected = replace(ACCOUNT, goals=("vocabulary",), theme=theme)
            assert await reads_of_the_account(database) == [expected] * 4

    @pytest.mark.requirement("SES-014")
    @pytest.mark.parametrize("goals", [(), ("vocabulary", "comprehension")], ids=["none", "two"])
    async def test_a_reading_session_keeps_the_goals_of_its_start(
        self, database: Database, goals: tuple[Skill, ...]
    ) -> None:
        reading = replace(READING, goals=goals)
        async with database.begin() as work:
            _ = await work.accounts.add(ACCOUNT, HASH)
            await work.books.add(BOOK, NOW, ACCOUNT.id)
            assert await work.reading_sessions.add(reading)

        async with database.begin() as work:
            await work.accounts.set_goals(ACCOUNT.id, ("reading_speed",))
            added_again = await work.reading_sessions.add(
                replace(reading, goals=("reading_speed",))
            )

        assert not added_again
        async with database.begin() as work:
            assert await work.reading_sessions.get(reading.id) == reading
            assert await work.reading_sessions.read(reading.id) == reading
            assert list(await work.reading_sessions.unfinished(ACCOUNT.id)) == [reading]

        stopped = replace(AWAITING, goals=goals)
        async with database.begin() as work:
            await work.reading_sessions.record_stop(stopped)
        async with database.begin() as work:
            assert await work.reading_sessions.read(reading.id) == stopped
            assert list(await work.reading_sessions.unfinished(ACCOUNT.id)) == [stopped]

    @pytest.mark.requirement("SES-014")
    @pytest.mark.parametrize(
        "session",
        [
            replace(COMPLETED, goals=("vocabulary", "reading_speed")),
            replace(HANDED_IN, goals=("comprehension",)),
            COMPLETED,
            HANDED_IN,
        ],
        ids=["a summary", "no summary", "a summary, no goals", "no summary, no goals"],
    )
    async def test_a_handed_in_reading_session_keeps_its_goals(
        self, database: Database, session: Completed | CompletedWithoutSummary
    ) -> None:
        async with database.begin() as work:
            _ = await work.accounts.add(ACCOUNT, HASH)
            await work.books.add(BOOK, NOW, ACCOUNT.id)
            _ = await work.reading_sessions.add(replace(READING, goals=session.goals))
            await work.reading_sessions.record_stop(replace(AWAITING, goals=session.goals))
            if isinstance(session, Completed):
                await work.reading_sessions.record_summary(session)
            else:
                await work.reading_sessions.record_completion(session)

        async with database.begin() as work:
            assert await work.reading_sessions.get(session.id) == session
            assert await work.reading_sessions.read(session.id) == session
            assert list(await work.reading_sessions.handed_in(ACCOUNT.id)) == [session]

    @pytest.mark.requirement("SES-007")
    async def test_a_discarded_session_is_gone_and_its_identifier_is_remembered(
        self, database: Database
    ) -> None:
        async with database.begin() as work:
            _ = await work.accounts.add(ACCOUNT, HASH)
            await work.books.add(BOOK, NOW, ACCOUNT.id)
            _ = await work.reading_sessions.add(READING)
            before = await work.reading_sessions.is_discarded(READING.id)

        for _ in range(2):
            async with database.begin() as work:
                await work.reading_sessions.discard(READING.id)

        async with database.begin() as work:
            stored = await work.reading_sessions.get(READING.id)
            after = await work.reading_sessions.is_discarded(READING.id)

        assert (before, stored, after) == (False, None, True)

    async def test_a_pending_assessment_is_claimed_once_it_is_due(self, database: Database) -> None:
        await store_completed_session(database)
        async with database.begin() as work:
            await work.assessments.enqueue(COMPLETED.id, NOW)

        async with database.begin() as work:
            too_early = await work.assessments.claim(NOW - MINUTE)
            due = await work.assessments.claim(NOW)

        assert too_early is None
        assert due == PendingAssessment(session=COMPLETED.id, language=None, attempts=0)

    @pytest.mark.requirement("ASM-003")
    async def test_a_postponed_assessment_waits_and_counts_the_attempt(
        self, database: Database
    ) -> None:
        await store_completed_session(database)
        async with database.begin() as work:
            await work.assessments.enqueue(COMPLETED.id, NOW)
            pending = await work.assessments.claim(NOW)
            assert pending is not None
            await work.assessments.postpone(pending, NOW + 5 * MINUTE)

        async with database.begin() as work:
            too_early = await work.assessments.claim(NOW + 4 * MINUTE)
            due = await work.assessments.claim(NOW + 5 * MINUTE)

        assert too_early is None
        assert due == PendingAssessment(session=COMPLETED.id, language=None, attempts=1)

    @pytest.mark.requirement("ASM-013")
    async def test_a_released_assessment_is_due_at_once_in_its_language(
        self, database: Database
    ) -> None:
        await store_completed_session(database)
        async with database.begin() as work:
            await work.assessments.enqueue(COMPLETED.id, NOW + timedelta(days=1))
            await work.assessments.release(COMPLETED.id, Language("nl"), NOW)

        async with database.begin() as work:
            due = await work.assessments.claim(NOW)

        assert due == PendingAssessment(session=COMPLETED.id, language=Language("nl"), attempts=0)

    @pytest.mark.requirement("ASM-013")
    async def test_an_attempted_assessment_keeps_its_wait_when_released_again(
        self, database: Database
    ) -> None:
        await store_completed_session(database)
        async with database.begin() as work:
            await work.assessments.enqueue(COMPLETED.id, NOW)
            pending = await work.assessments.claim(NOW)
            assert pending is not None
            await work.assessments.postpone(pending, NOW + 5 * MINUTE)
            await work.assessments.release(COMPLETED.id, Language("fr"), NOW)

        async with database.begin() as work:
            too_early = await work.assessments.claim(NOW + 4 * MINUTE)
            due = await work.assessments.claim(NOW + 5 * MINUTE)

        assert too_early is None
        assert due == PendingAssessment(session=COMPLETED.id, language=Language("fr"), attempts=1)

    @pytest.mark.requirement("ASM-010")
    async def test_an_assessment_to_retry_now_is_due_and_its_attempt_does_not_count(
        self, database: Database
    ) -> None:
        await store_completed_session(database)
        async with database.begin() as work:
            await work.assessments.enqueue(COMPLETED.id, NOW)
            pending = await work.assessments.claim(NOW)
            assert pending is not None
            await work.assessments.postpone(pending, NOW + 5 * MINUTE)
            await work.assessments.retry_now(pending, NOW + MINUTE)

        async with database.begin() as work:
            due = await work.assessments.claim(NOW + MINUTE)

        assert due == PendingAssessment(session=COMPLETED.id, language=None, attempts=0)

    @pytest.mark.requirement("ASM-003")
    async def test_a_removed_assessment_is_no_longer_pending(self, database: Database) -> None:
        await store_completed_session(database)
        async with database.begin() as work:
            await work.assessments.enqueue(COMPLETED.id, NOW)
            before = await work.assessments.pending_of(COMPLETED.id)
            await work.assessments.remove(COMPLETED.id)

        async with database.begin() as work:
            after = await work.assessments.pending_of(COMPLETED.id)
            pending = await work.assessments.claim(NOW + timedelta(days=1))

        assert before == PendingAssessment(session=COMPLETED.id, language=None, attempts=0)
        assert (after, pending) == (None, None)

    @pytest.mark.requirement("ASM-001")
    async def test_a_recorded_assessment_is_stored_and_no_longer_pending(
        self, database: Database
    ) -> None:
        await store_completed_session(database)
        async with database.begin() as work:
            await work.assessments.enqueue(COMPLETED.id, NOW)
            before = await work.assessments.of_session(COMPLETED.id)
            await work.assessments.record(ASSESSMENT)

        async with database.begin() as work:
            stored = await work.assessments.of_session(COMPLETED.id)
            pending = await work.assessments.claim(NOW + timedelta(days=1))

        assert (before, stored, pending) == (None, ASSESSMENT, None)

    @pytest.mark.requirement("QUIZ-007")
    @pytest.mark.requirement("QUIZ-006")
    async def test_a_question_keeps_its_kind_and_a_finding_where_its_quote_is(
        self, database: Database
    ) -> None:
        await store_completed_session(database)
        basic, other = ASSESSMENT.questions
        wrong, missing = ASSESSMENT.findings
        assessment = replace(
            ASSESSMENT,
            findings=(replace(wrong, quoted=True, page=12), replace(missing, quoted=True)),
            questions=(basic, replace(other, kind="inferential")),
        )
        async with database.begin() as work:
            await work.assessments.record(assessment)

        async with database.begin() as work:
            stored = await work.assessments.of_session(COMPLETED.id)

        assert stored == assessment

    @pytest.mark.requirement("ASM-001")
    async def test_the_first_assessment_of_a_reading_session_is_kept(
        self, database: Database
    ) -> None:
        await store_completed_session(database)
        second = replace(ASSESSMENT, id=AssessmentId(UUID(int=99)), findings=(), questions=())
        async with database.begin() as work:
            await work.assessments.record(ASSESSMENT)

        async with database.begin() as work:
            await work.assessments.record(second)

        async with database.begin() as work:
            assert await work.assessments.of_session(COMPLETED.id) == ASSESSMENT

    @pytest.mark.requirement("SES-010")
    async def test_a_stated_reading_time_replaces_the_earlier_one(self, database: Database) -> None:
        await store_completed_session(database)
        first = StatedReadingTime(COMPLETED.id, 12, NOW + 30 * MINUTE)
        second = StatedReadingTime(COMPLETED.id, 20, NOW + 31 * MINUTE)
        async with database.begin() as work:
            none = await work.reading_sessions.reading_times([COMPLETED.id])
            await work.reading_sessions.record_reading_time(first)
            await work.reading_sessions.record_reading_time(second)

        async with database.begin() as work:
            stored = await work.reading_sessions.reading_times([COMPLETED.id])
            others = await work.reading_sessions.reading_times([ReadingSessionId(UUID(int=99))])
            empty = await work.reading_sessions.reading_times([])

        assert (list(none), list(stored)) == ([], [second])
        assert (list(others), list(empty)) == ([], [])

    @pytest.mark.requirement("QUIZ-002")
    async def test_the_first_answer_to_a_question_is_kept(self, database: Database) -> None:
        await store_completed_session(database)
        first, second = ASSESSMENT.questions
        given = [Answer(second.id, 1, NOW), Answer(first.id, 2, NOW + MINUTE)]
        async with database.begin() as work:
            await work.assessments.record(ASSESSMENT)
            none = await work.assessments.answers(COMPLETED.id)
            for answer in [*given, Answer(first.id, 0, NOW + 2 * MINUTE)]:
                await work.assessments.add_answer(answer)

        async with database.begin() as work:
            stored = await work.assessments.answers(COMPLETED.id)

        assert (list(none), list(stored)) == ([], [given[1], given[0]])

    @pytest.mark.requirement("SES-015")
    @pytest.mark.parametrize("day", [None, date(2026, 3, 15)], ids=["no day", "a day"])
    async def test_a_reading_session_keeps_its_day_in_each_state_and_list(
        self, database: Database, day: date | None
    ) -> None:
        reading = replace(READING, day=day)
        awaiting = replace(AWAITING, day=day)
        completed = replace(COMPLETED, day=day)
        async with database.begin() as work:
            _ = await work.accounts.add(ACCOUNT, HASH)
            await work.books.add(BOOK, NOW, ACCOUNT.id)
            _ = await work.reading_sessions.add(reading)
            assert await work.reading_sessions.get(reading.id) == reading
            assert await work.reading_sessions.read(reading.id) == reading
            assert list(await work.reading_sessions.unfinished(ACCOUNT.id)) == [reading]
            await work.reading_sessions.record_stop(awaiting)
            assert await work.reading_sessions.get(reading.id) == awaiting
            assert await work.reading_sessions.read(reading.id) == awaiting
            assert list(await work.reading_sessions.unfinished(ACCOUNT.id)) == [awaiting]
            await work.reading_sessions.record_summary(completed)

        async with database.begin() as work:
            assert await work.reading_sessions.get(reading.id) == completed
            assert await work.reading_sessions.read(reading.id) == completed
            assert list(await work.reading_sessions.handed_in(ACCOUNT.id)) == [completed]

    @pytest.mark.requirement("SES-015")
    async def test_a_reading_session_without_a_summary_keeps_its_day(
        self, database: Database
    ) -> None:
        handed_in = replace(HANDED_IN, day=date(2026, 3, 15))
        async with database.begin() as work:
            _ = await work.accounts.add(ACCOUNT, HASH)
            await work.books.add(BOOK, NOW, ACCOUNT.id)
            _ = await work.reading_sessions.add(replace(READING, day=handed_in.day))
            await work.reading_sessions.record_stop(replace(AWAITING, day=handed_in.day))
            await work.reading_sessions.record_completion(handed_in)

        async with database.begin() as work:
            assert await work.reading_sessions.get(handed_in.id) == handed_in
            assert await work.reading_sessions.read(handed_in.id) == handed_in
            assert list(await work.reading_sessions.handed_in(ACCOUNT.id)) == [handed_in]

    async def test_what_is_stored_of_several_reading_sessions_is_read_together(
        self, database: Database
    ) -> None:
        """Each bulk read gives what the read of one reading session gives, or no entry."""
        assessed, bare, pending, nothing = [
            ReadingSessionId(UUID(int=number)) for number in (3, 61, 62, 63)
        ]
        other = replace(
            ASSESSMENT,
            id=AssessmentId(UUID(int=71)),
            session=bare,
            findings=(),
            questions=(),
        )
        asked = replace(
            ASSESSMENT,
            id=AssessmentId(UUID(int=72)),
            session=pending,
            findings=ASSESSMENT.findings[1:],
            questions=(replace(ASSESSMENT.questions[0], id=QuestionId(UUID(int=73))),),
        )
        await store_completed_session(database)
        first, second = ASSESSMENT.questions
        async with database.begin() as work:
            for session in (bare, pending, nothing):
                _ = await work.reading_sessions.add(replace(READING, id=session))
                await work.reading_sessions.record_stop(replace(AWAITING, id=session))
                await work.reading_sessions.record_completion(replace(HANDED_IN, id=session))
            await work.assessments.record(ASSESSMENT)
            await work.assessments.record(other)
            await work.assessments.record(asked)
            # Recording ends what is pending, so this is queued after it.
            await work.assessments.enqueue(pending, NOW)
            await work.assessments.enqueue(nothing, NOW)
            await work.assessments.release(nothing, Language("nl"), NOW)
            for answer in (
                Answer(second.id, 1, NOW),
                Answer(first.id, 2, NOW + MINUTE),
                Answer(asked.questions[0].id, 0, NOW),
            ):
                await work.assessments.add_answer(answer)

        wanted = [nothing, pending, bare, assessed, ReadingSessionId(UUID(int=99))]
        async with database.begin() as work:
            assessments = work.assessments
            found = await assessments.of_sessions(wanted)
            answered = await assessments.answers_of_sessions(wanted)
            due = await assessments.pending_of_sessions(wanted)
            none = (
                await assessments.of_sessions([]),
                await assessments.answers_of_sessions([]),
                await assessments.pending_of_sessions([]),
            )
            singles = {each: await assessments.of_session(each) for each in wanted}
            single_answers = {each: list(await assessments.answers(each)) for each in wanted}
            single_due = {each: await assessments.pending_of(each) for each in wanted}

        assert dict(found) == {key: value for key, value in singles.items() if value is not None}
        assert set(found) == {assessed, bare, pending}
        assert {key: list(value) for key, value in answered.items()} == {
            key: value for key, value in single_answers.items() if value
        }
        assert [each.question for each in answered[assessed]] == [first.id, second.id]
        assert dict(due) == {key: value for key, value in single_due.items() if value is not None}
        assert set(due) == {pending, nothing}
        assert [dict(each) for each in none] == [{}, {}, {}]

    @pytest.mark.requirement("DUR-001")
    async def test_a_unit_of_work_that_fails_stores_nothing(self, database: Database) -> None:
        async def fail_after_a_write() -> None:
            async with database.begin() as work:
                _ = await work.accounts.add(ACCOUNT, HASH)
                await work.books.add(BOOK, NOW, ACCOUNT.id)
                raise RuntimeError("the unit of work fails")

        with pytest.raises(RuntimeError, match="the unit of work fails"):
            await fail_after_a_write()

        async with database.begin() as work:
            assert list(await work.books.list_all()) == []

    @pytest.mark.requirement("BOOK-005")
    async def test_a_book_keeps_its_author_and_its_cover(self, database: Database) -> None:
        async with database.begin() as work:
            _ = await work.accounts.add(ACCOUNT, HASH)
            await work.books.add(BOOK, NOW, ACCOUNT.id)
            await work.books.add(AUTHORED, NOW + MINUTE, ACCOUNT.id, COVER)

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
                _ = await work.accounts.add(ACCOUNT, HASH)
                await work.books.add(AUTHORED, NOW, ACCOUNT.id, COVER)
                raise RuntimeError("the unit of work fails")

        with pytest.raises(RuntimeError, match="the unit of work fails"):
            await fail_after_a_write()

        async with database.begin() as work:
            assert list(await work.books.list_all()) == []
            assert await work.books.cover(AUTHORED.id) is None


class PageContract:
    """The tests of scans and finished books. A subclass supplies the ``database`` fixture."""

    @pytest.mark.requirement("SCAN-001")
    async def test_reading_intervals_are_stored_replaced_and_read_in_each_list(
        self, database: Database
    ) -> None:
        paused = replace(AWAITING, stopped_at=NOW + 30 * MINUTE, pauses=(PAUSE,))
        running = replace(
            READING, pauses=(PAUSE, Pause(NOW + 30 * MINUTE, NOW + 40 * MINUTE, date(2026, 3, 14)))
        )
        async with database.begin() as work:
            assert await work.accounts.add(ACCOUNT, HASH)
            await work.books.add(BOOK, NOW, ACCOUNT.id)
            assert await work.reading_sessions.add(READING)
            await work.reading_sessions.record_timer(paused)
        async with database.begin() as work:
            stopped = await work.reading_sessions.get(READING.id)
            await work.reading_sessions.record_timer(running)

        async with database.begin() as work:
            found = [
                await work.reading_sessions.get(READING.id),
                await work.reading_sessions.read(READING.id),
                *await work.reading_sessions.unfinished(ACCOUNT.id),
            ]

        assert (stopped, found) == (paused, [running] * 3)

    @pytest.mark.parametrize(
        "handed_in",
        [replace(COMPLETED, pauses=(PAUSE,)), replace(HANDED_IN, pauses=(PAUSE,))],
        ids=["with a summary", "without one"],
    )
    async def test_a_hand_in_keeps_the_reading_intervals_that_it_ends_with(
        self, database: Database, handed_in: Completed | CompletedWithoutSummary
    ) -> None:
        stored = replace(handed_in, stopped_at=NOW + 30 * MINUTE)
        async with database.begin() as work:
            assert await work.accounts.add(ACCOUNT, HASH)
            await work.books.add(BOOK, NOW, ACCOUNT.id)
            assert await work.reading_sessions.add(READING)
            if isinstance(stored, Completed):
                await work.reading_sessions.record_summary(stored)
            else:
                await work.reading_sessions.record_completion(stored)

        async with database.begin() as work:
            found = await work.reading_sessions.read(READING.id)
            listed = await work.reading_sessions.handed_in(ACCOUNT.id)

        assert (found, list(listed)) == (stored, [stored])

    async def test_the_scans_of_a_running_reading_session_take_its_last_stop(
        self, database: Database
    ) -> None:
        running = replace(READING, pauses=(PAUSE,))
        scan = replace(SCANNED, stopped_at=PAUSE.stopped_at, handed_in_at=None)
        async with database.begin() as work:
            assert await work.accounts.add(ACCOUNT, HASH)
            await work.books.add(BOOK, NOW, ACCOUNT.id)
            assert await work.reading_sessions.add(READING)
            await work.reading_sessions.record_timer(running)
            assert await work.pages.add(scan)

        async with database.begin() as work:
            found = [
                await work.pages.scan(scan.id),
                *await work.pages.of_sessions([READING.id]),
                *await work.pages.history(ACCOUNT.id, BOOK.id),
            ]

        assert found == [scan] * 3

    @pytest.mark.parametrize("by_book", [False, True], ids=["discarded", "deleted with its book"])
    async def test_a_discard_and_a_deleted_book_leave_no_reading_interval(
        self, database: Database, *, by_book: bool
    ) -> None:
        async with database.begin() as work:
            assert await work.accounts.add(ACCOUNT, HASH)
            await work.books.add(BOOK, NOW, ACCOUNT.id)
            assert await work.reading_sessions.add(READING)
            await work.reading_sessions.record_timer(replace(READING, pauses=(PAUSE,)))

        async with database.begin() as work:
            await work.reading_sessions.discard(READING.id)
            if by_book:
                await work.books.remove(BOOK.id)

        async with database.begin() as work:
            assert await work.reading_sessions.read(READING.id) is None

    async def test_a_scan_is_read_back_with_its_pages_in_order(self, database: Database) -> None:
        await store_completed_session(database)
        async with database.begin() as work:
            added = await work.pages.add(SCANNED)

        async with database.begin() as work:
            found = await work.pages.scan(SCANNED.id)
            missing = await work.pages.scan(ScanId(UUID(int=99)))
            count = await work.pages.count(READING.id)
            history = await work.pages.history(ACCOUNT.id, BOOK.id)
            of_another = await work.pages.history(AccountId(UUID(int=99)), BOOK.id)

        assert added
        assert (found, missing, count) == (SCANNED, None, 1)
        assert (list(history), list(of_another)) == ([SCANNED], [])

    @pytest.mark.requirement("SCAN-009")
    @pytest.mark.requirement("SCAN-001")
    async def test_each_orientation_of_a_page_is_read_back_and_none_where_none_was_stored(
        self, database: Database
    ) -> None:
        orientations = (*ORIENTATIONS, None)
        pages = tuple(
            Page(
                number=number,
                words=2,
                digest=PageDigest(str(number) * 64),
                text=PageText("A fox."),
                framing="whole",
                legibility="clear",
                orientation=orientation,
            )
            for number, orientation in enumerate(orientations, start=1)
        )
        scan = replace(SCANNED, pages=pages)
        await store_completed_session(database)
        async with database.begin() as work:
            _ = await work.pages.add(scan)

        async with database.begin() as work:
            found = await work.pages.scan(scan.id)

        assert found is not None
        assert [page.orientation for page in found.pages] == list(orientations)

    async def test_scans_are_listed_in_the_order_in_which_their_photos_were_taken(
        self, database: Database
    ) -> None:
        await store_completed_session(database)
        # A retake of a photo that is not stored, as after a restore from a backup.
        taken_before = replace(
            SCANNED,
            id=ScanId(UUID(int=8)),
            taken_at=NOW + 20 * MINUTE,
            retake_of=ScanId(UUID(int=99)),
        )
        async with database.begin() as work:
            _ = await work.pages.add(SCANNED)
            _ = await work.pages.add(taken_before)

        async with database.begin() as work:
            history = await work.pages.history(ACCOUNT.id, BOOK.id)

        assert list(history) == [taken_before, SCANNED]

    @pytest.mark.requirement("SCAN-004")
    async def test_an_identifier_in_use_keeps_its_scan(self, database: Database) -> None:
        await store_completed_session(database)
        async with database.begin() as work:
            _ = await work.pages.add(SCANNED)

        async with database.begin() as work:
            added = await work.pages.add(replace(SCANNED, model="another", pages=()))
            stored = await work.pages.scan(SCANNED.id)

        assert not added
        assert stored == SCANNED

    @pytest.mark.requirement("SCAN-010")
    async def test_a_cleared_scan_keeps_no_page_and_still_counts(self, database: Database) -> None:
        await store_completed_session(database)
        other = replace(SCANNED, id=ScanId(UUID(int=8)))
        async with database.begin() as work:
            _ = await work.pages.add(SCANNED)
            _ = await work.pages.add(other)

        async with database.begin() as work:
            await work.pages.clear(SCANNED.id)
            await work.pages.clear(SCANNED.id)
            found = await work.pages.scan(SCANNED.id)
            kept = await work.pages.scan(other.id)
            count = await work.pages.count(READING.id)

        assert found == replace(SCANNED, pages=())
        assert (kept, count) == (other, 2)

    async def test_the_scans_of_a_session_are_handed_in_once_and_those_of_another_are_not(
        self, database: Database
    ) -> None:
        other = replace(AWAITING, id=ReadingSessionId(UUID(int=31)))
        waiting = replace(SCANNED, id=ScanId(UUID(int=8)), handed_in_at=None)
        of_other = replace(waiting, id=ScanId(UUID(int=9)), session=other.id)
        await store_completed_session(database)
        async with database.begin() as work:
            _ = await work.reading_sessions.add(replace(READING, id=other.id))
            await work.reading_sessions.record_stop(other)
            for scan in (SCANNED, waiting, of_other):
                _ = await work.pages.add(scan)

        async with database.begin() as work:
            await work.pages.hand_in(READING.id, NOW + 40 * MINUTE)

        async with database.begin() as work:
            history = await work.pages.history(ACCOUNT.id, BOOK.id)
        handed_in = replace(waiting, handed_in_at=NOW + 40 * MINUTE)
        assert list(history) == [SCANNED, handed_in, of_other]

    @pytest.mark.requirement("SES-007")
    async def test_a_discard_deletes_the_scans_of_its_session_only(
        self, database: Database
    ) -> None:
        discarded = replace(AWAITING, id=ReadingSessionId(UUID(int=31)))
        scan = replace(SCANNED, id=ScanId(UUID(int=8)), session=discarded.id, handed_in_at=None)
        await store_completed_session(database)
        async with database.begin() as work:
            _ = await work.reading_sessions.add(replace(READING, id=discarded.id))
            await work.reading_sessions.record_stop(discarded)
            _ = await work.pages.add(SCANNED)
            _ = await work.pages.add(scan)

        async with database.begin() as work:
            await work.reading_sessions.discard(discarded.id)

        async with database.begin() as work:
            history = await work.pages.history(ACCOUNT.id, BOOK.id)
            gone = await work.pages.scan(scan.id)

        assert (list(history), gone) == ([SCANNED], None)

    async def test_a_finish_is_recorded_once_and_keeps_the_pages(self, database: Database) -> None:
        await store_completed_session(database)
        finished = FinishedBook(reader=ACCOUNT.id, book=BOOK.id, finished_at=NOW + 60 * MINUTE)
        async with database.begin() as work:
            _ = await work.pages.add(SCANNED)
            await work.pages.finish(finished)

        async with database.begin() as work:
            await work.pages.finish(finished)
            finishes = await work.pages.finishes(ACCOUNT.id, BOOK.id)
            found = await work.pages.scan(SCANNED.id)

        assert list(finishes) == [finished.finished_at]
        assert found == SCANNED

    async def test_a_finish_is_of_one_reader(self, database: Database) -> None:
        await store_completed_session(database)
        other = Account(id=AccountId(UUID(int=9)), name=AccountName("Anna"), role="reader")
        async with database.begin() as work:
            _ = await work.accounts.add(other, HASH)
            _ = await work.pages.add(SCANNED)

        async with database.begin() as work:
            await work.pages.finish(FinishedBook(other.id, BOOK.id, NOW + 60 * MINUTE))
            found = await work.pages.scan(SCANNED.id)
            finishes = await work.pages.finishes(ACCOUNT.id, BOOK.id)

        assert found == SCANNED
        assert list(finishes) == []


class TestMemoryPages(PageContract):
    @pytest.fixture
    def database(self) -> Database:
        return MemoryDatabase()


class TestPostgresPages(PageContract):
    @pytest.fixture
    def database(self, postgres: PostgresDatabase) -> Database:
        return postgres


class TestMemoryStorage(StorageContract):
    @pytest.fixture
    def database(self) -> Database:
        return MemoryDatabase()


class TestPostgresStorage(StorageContract):
    @pytest.fixture
    def database(self, postgres: PostgresDatabase) -> Database:
        return postgres
