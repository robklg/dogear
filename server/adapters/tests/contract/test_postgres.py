"""What holds for PostgreSQL only: the locks between units of work, and its errors."""

import asyncio
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
from sqlalchemy import make_url, text
from sqlalchemy.exc import IntegrityError

from dogear_adapters.fakes import FixedClock
from dogear_adapters.postgres.storage import PostgresDatabase, create_engine
from dogear_application.ports import KeptAnswer, KeptPhoto, PasswordHash, RawAnswer
from dogear_application.rewards import ThemeUseCases
from dogear_domain.accounts import Account, AccountName, Theme, ThemePurchase
from dogear_domain.assessment import (
    Answer,
    Assessment,
    ModelId,
    Origin,
    Question,
    RubricVersion,
)
from dogear_domain.books import Book, BookTitle
from dogear_domain.challenges import ChallengeAnswer, ChallengeOffer
from dogear_domain.identifiers import (
    AccountId,
    AssessmentId,
    BookId,
    ChallengeId,
    QuestionId,
    ReadingSessionId,
    ScanId,
    SummaryId,
)
from dogear_domain.language import Language
from dogear_domain.photo import Photo
from dogear_domain.reading import (
    AwaitingSummary,
    Completed,
    Page,
    PageDigest,
    PageText,
    Reading,
    Scan,
    Summary,
    SummaryText,
)
from dogear_domain.rejection import Rejected
from dogear_logs.lines import line_of

NOW = datetime(2026, 3, 14, 16, 0, tzinfo=UTC)
STORAGE_LOGGER = "dogear_adapters.postgres.storage"
ACCOUNT = Account(id=AccountId(UUID(int=1)), name=AccountName("Bookworm"), role="reader")
BOOK = Book(
    id=BookId(UUID(int=2)),
    title=BookTitle("The Fox and the Crow"),
    language=Language("en"),
    page_count=None,
)


def completed(number: int) -> Completed:
    return Completed(
        id=ReadingSessionId(UUID(int=number)),
        reader=ACCOUNT.id,
        book=BOOK.id,
        started_at=NOW,
        stopped_at=NOW,
        summary=Summary(
            id=SummaryId(UUID(int=100 + number)),
            text=SummaryText(f"Summary {number}."),
            written_at=NOW,
        ),
    )


@pytest.mark.requirement("ASM-004")
async def test_a_held_assessment_is_given_to_no_other_unit_of_work(
    postgres: PostgresDatabase,
) -> None:
    sessions = [completed(1), completed(2)]
    async with postgres.begin() as work:
        _ = await work.accounts.add(ACCOUNT, PasswordHash("a hash"))
        await work.books.add(BOOK, NOW, ACCOUNT.id)
        for session in sessions:
            reading = Reading(
                id=session.id, reader=session.reader, book=session.book, started_at=NOW
            )
            _ = await work.reading_sessions.add(reading)
            await work.reading_sessions.record_stop(
                AwaitingSummary(
                    id=session.id,
                    reader=session.reader,
                    book=session.book,
                    started_at=NOW,
                    stopped_at=NOW,
                )
            )
            await work.reading_sessions.record_summary(session)
            await work.assessments.enqueue(session.id, NOW)

    async with postgres.begin() as first, postgres.begin() as second, postgres.begin() as third:
        held = await first.assessments.claim(NOW)
        other = await second.assessments.claim(NOW)
        none_left = await third.assessments.claim(NOW)

    assert held is not None
    assert other is not None
    assert {held.session, other.session} == {session.id for session in sessions}
    assert none_left is None


async def test_a_scan_without_its_moment_was_handed_in_at_the_stop_of_its_session(
    postgres: PostgresDatabase,
) -> None:
    """An earlier version of the core server stored a summary and recorded no moment."""
    session = completed(1)
    waiting = AwaitingSummary(
        id=session.id, reader=session.reader, book=session.book, started_at=NOW, stopped_at=NOW
    )
    scan = Scan(
        id=ScanId(UUID(int=7)),
        session=session.id,
        stopped_at=NOW,
        handed_in_at=None,
        taken_at=NOW,
        model="a-model",
        pages=(),
    )
    async with postgres.begin() as work:
        _ = await work.accounts.add(ACCOUNT, PasswordHash("a hash"))
        await work.books.add(BOOK, NOW, ACCOUNT.id)
        _ = await work.reading_sessions.add(
            Reading(id=session.id, reader=session.reader, book=session.book, started_at=NOW)
        )
        await work.reading_sessions.record_stop(waiting)
        _ = await work.pages.add(scan)
        before = await work.pages.scan(scan.id)
        await work.reading_sessions.record_summary(session)

    async with postgres.begin() as work:
        after = await work.pages.scan(scan.id)

    assert (before, after) == (scan, replace(scan, handed_in_at=NOW))


@pytest.mark.requirement("SCAN-001")
async def test_a_stored_orientation_that_does_not_exist_is_a_fault(
    postgres: PostgresDatabase,
) -> None:
    session = completed(1)
    page = Page(
        number=1,
        words=2,
        digest=PageDigest("a" * 64),
        text=PageText("A fox."),
        framing="whole",
        legibility="clear",
    )
    scan = Scan(
        id=ScanId(UUID(int=7)),
        session=session.id,
        stopped_at=NOW,
        handed_in_at=None,
        taken_at=NOW,
        model="a-model",
        pages=(page,),
    )
    async with postgres.begin() as work:
        _ = await work.accounts.add(ACCOUNT, PasswordHash("a hash"))
        await work.books.add(BOOK, NOW, ACCOUNT.id)
        _ = await work.reading_sessions.add(
            Reading(id=session.id, reader=session.reader, book=session.book, started_at=NOW)
        )
        await work.reading_sessions.record_stop(
            AwaitingSummary(
                id=session.id,
                reader=session.reader,
                book=session.book,
                started_at=NOW,
                stopped_at=NOW,
            )
        )
        _ = await work.pages.add(scan)
    async with postgres.engine.begin() as connection:
        _ = await connection.execute(text("UPDATE pages SET orientation = 'crooked'"))

    with pytest.raises(ValueError, match="unknown orientation: crooked"):
        async with postgres.begin() as work:
            _ = await work.pages.scan(scan.id)


@pytest.mark.requirement("SCAN-001")
@pytest.mark.parametrize(
    ("statement", "fault"),
    [
        ("UPDATE pages SET framing = 'crooked'", "unknown framing"),
        ("UPDATE pages SET legibility = 'crooked'", "unknown legibility"),
    ],
)
async def test_a_stored_judgement_that_does_not_exist_is_a_fault(
    postgres: PostgresDatabase, statement: str, fault: str
) -> None:
    session = completed(1)
    page = Page(
        number=1,
        words=2,
        digest=PageDigest("a" * 64),
        text=PageText("A fox."),
        framing="whole",
        legibility="clear",
    )
    scan = Scan(
        id=ScanId(UUID(int=7)),
        session=session.id,
        stopped_at=NOW,
        handed_in_at=None,
        taken_at=NOW,
        model="a-model",
        pages=(page,),
    )
    async with postgres.begin() as work:
        _ = await work.accounts.add(ACCOUNT, PasswordHash("a hash"))
        await work.books.add(BOOK, NOW, ACCOUNT.id)
        _ = await work.reading_sessions.add(
            Reading(id=session.id, reader=session.reader, book=session.book, started_at=NOW)
        )
        await work.reading_sessions.record_stop(
            AwaitingSummary(
                id=session.id,
                reader=session.reader,
                book=session.book,
                started_at=NOW,
                stopped_at=NOW,
            )
        )
        _ = await work.pages.add(scan)
    async with postgres.engine.begin() as connection:
        _ = await connection.execute(text(statement))

    with pytest.raises(ValueError, match=fault):
        async with postgres.begin() as work:
            _ = await work.pages.scan(scan.id)


@pytest.mark.requirement("ACC-009")
@pytest.mark.requirement("ACC-011")
@pytest.mark.parametrize(
    ("statement", "fault"),
    [
        ("UPDATE accounts SET goals = '{spelling}'", "unknown skill"),
        ("UPDATE accounts SET theme = 'sepia'", "unknown theme"),
    ],
)
async def test_a_stored_choice_that_is_on_no_list_is_a_fault(
    postgres: PostgresDatabase, statement: str, fault: str
) -> None:
    async with postgres.begin() as work:
        _ = await work.accounts.add(ACCOUNT, PasswordHash("a hash"))
    async with postgres.engine.begin() as connection:
        _ = await connection.execute(text(statement))

    with pytest.raises(ValueError, match=fault):
        async with postgres.begin() as work:
            _ = await work.accounts.account(ACCOUNT.id)


@pytest.mark.requirement("THEME-001")
async def test_a_stored_purchase_of_an_unknown_theme_is_a_fault(
    postgres: PostgresDatabase,
) -> None:
    async with postgres.begin() as work:
        _ = await work.accounts.add(ACCOUNT, PasswordHash("a hash"))
        await work.purchases.add(ThemePurchase(ACCOUNT.id, "meadow", 700, NOW))
    async with postgres.engine.begin() as connection:
        _ = await connection.execute(text("UPDATE theme_purchases SET theme = 'sepia'"))

    with pytest.raises(ValueError, match="unknown theme"):
        async with postgres.begin() as work:
            _ = await work.purchases.of_account(ACCOUNT.id)


@pytest.mark.requirement("THEME-006")
@pytest.mark.parametrize(
    ("second", "refusal"),
    [("deep_sea", "balance_too_low"), ("meadow", "theme_owned")],
    ids=["of two themes", "of the same theme"],
)
async def test_two_purchases_at_once_store_one_and_spend_no_more_than_the_balance(
    postgres: PostgresDatabase, second: Theme, refusal: str
) -> None:
    await store_points_for_one_theme(postgres)
    first = ThemeUseCases(postgres, FixedClock(NOW))
    prices: dict[Theme, int] = {"meadow": 700, "deep_sea": 1400}

    results = await asyncio.gather(
        first.buy(ACCOUNT, "meadow", 700), first.buy(ACCOUNT, second, prices[second])
    )

    bought = [each for each in results if not isinstance(each, Rejected)]
    refused = [each for each in results if isinstance(each, Rejected)]
    assert len(bought) == 1
    async with postgres.begin() as work:
        stored = await work.purchases.of_account(ACCOUNT.id)
    assert len(stored) == 1
    # Either of the two comes first. The other one is refused for what it then finds.
    assert [each.code for each in refused] == [refusal]
    assert bought[0].points == 1410 - stored[0].price


async def store_points_for_one_theme(database: PostgresDatabase) -> None:
    """Met checks of words worth 1410 points: enough for either theme and not for both."""
    day = NOW.date()
    async with database.begin() as work:
        _ = await work.accounts.add(ACCOUNT, PasswordHash("a hash"))
        for number in range(94):
            offer = ChallengeOffer(
                ChallengeId(UUID(int=9000 + number)),
                ACCOUNT.id,
                "earlier_words",
                NOW,
                day + timedelta(days=number),
                target=1,
            )
            question = Question(
                QuestionId(UUID(int=9500 + number)), "What?", ("a", "b", "c"), 0, "A.", 1, "word"
            )
            assert await work.challenges.add(offer, (question,))
            await work.challenges.add_answer(offer.id, ChallengeAnswer("accepted", NOW, day))
            await work.challenges.add_question_answer(Answer(question.id, 0, NOW))


@pytest.mark.requirement("QUIZ-007")
async def test_a_stored_kind_of_question_that_does_not_exist_is_a_fault(
    postgres: PostgresDatabase,
) -> None:
    session = completed(1)
    asked = Question(QuestionId(UUID(int=30)), "Who?", ("a", "b", "c"), 0, "quote", None)
    assessment = Assessment(
        id=AssessmentId(UUID(int=5)),
        session=session.id,
        findings=(),
        questions=(asked,),
        origin=Origin(ModelId("model-a"), RubricVersion("assessment-2")),
        assessed_at=NOW,
    )
    async with postgres.begin() as work:
        _ = await work.accounts.add(ACCOUNT, PasswordHash("a hash"))
        await work.books.add(BOOK, NOW, ACCOUNT.id)
        _ = await work.reading_sessions.add(
            Reading(id=session.id, reader=session.reader, book=session.book, started_at=NOW)
        )
        await work.assessments.record(assessment)
    async with postgres.engine.begin() as connection:
        _ = await connection.execute(text("UPDATE questions SET kind = 'trick'"))

    with pytest.raises(ValueError, match="unknown kind"):
        async with postgres.begin() as work:
            _ = await work.assessments.of_session(session.id)


@pytest.mark.requirement("PRIV-006")
@pytest.mark.parametrize(
    ("statement", "fault"),
    [
        ("UPDATE raw_answers SET kind = 'gossip'", "unknown kind"),
        ("UPDATE kept_photos SET media_type = 'text/plain'", "unknown media type"),
    ],
)
async def test_a_stored_kept_record_that_cannot_be_read_is_a_fault(
    postgres: PostgresDatabase, statement: str, fault: str
) -> None:
    session = completed(1)
    scan = ScanId(UUID(int=7))
    raw = RawAnswer(text="{}", stop_reason="end_turn", model="m", instructions="v")
    async with postgres.begin() as work:
        _ = await work.accounts.add(ACCOUNT, PasswordHash("a hash"))
        await work.books.add(BOOK, NOW, ACCOUNT.id)
        _ = await work.reading_sessions.add(
            Reading(id=session.id, reader=session.reader, book=session.book, started_at=NOW)
        )
        await work.kept.add_photo(
            KeptPhoto(scan, session.id, Photo(b"\xff\xd8\xff", "image/jpeg"), NOW)
        )
        await work.kept.add_answers(
            [KeptAnswer(UUID(int=8), session.id, scan, "page_reading", raw, NOW)]
        )
    async with postgres.engine.begin() as connection:
        _ = await connection.execute(text(statement))

    with pytest.raises(ValueError, match=fault):
        async with postgres.begin() as work:
            _ = await work.kept.of_session(session.id)


async def test_an_error_of_the_database_holds_no_parameter_of_its_statement(
    postgres: PostgresDatabase,
) -> None:
    async with postgres.begin() as work:
        _ = await work.accounts.add(ACCOUNT, PasswordHash("a hash"))
        await work.books.add(BOOK, NOW, ACCOUNT.id)

    with pytest.raises(IntegrityError) as raised:
        async with postgres.begin() as work:
            await work.books.add(BOOK, NOW, ACCOUNT.id)

    assert BOOK.title not in str(raised.value)


@pytest.mark.requirement("SYS-001")
async def test_a_database_that_refuses_the_connection_is_not_reachable(
    database_url: str, caplog: pytest.LogCaptureFixture
) -> None:
    nowhere = make_url(database_url).set(host="127.0.0.1", port=1)
    engine = create_engine(nowhere.render_as_string(hide_password=False), pooled=False)

    reachable = await PostgresDatabase(engine).reachable()
    await engine.dispose()

    assert not reachable
    (record,) = [record for record in caplog.records if record.name == STORAGE_LOGGER]
    assert line_of(record)["event"] == "database_unreachable"
    assert line_of(record)["level"] == "warning"


@pytest.mark.requirement("SES-002")
async def test_the_database_refuses_a_pause_that_ends_before_it_starts(
    postgres: PostgresDatabase,
) -> None:
    session = ReadingSessionId(UUID(int=3))
    async with postgres.begin() as work:
        assert await work.accounts.add(ACCOUNT, PasswordHash("a hash"))
        await work.books.add(BOOK, NOW, ACCOUNT.id)
        assert await work.reading_sessions.add(Reading(session, ACCOUNT.id, BOOK.id, NOW))

    with pytest.raises(IntegrityError):
        async with postgres.engine.begin() as connection:
            _ = await connection.execute(
                text(
                    "INSERT INTO reading_pauses "
                    "(reading_session_id, place, stopped_at, resumed_at) "
                    "VALUES (:session, 0, now(), now() - interval '1 second')"
                ),
                {"session": session},
            )


@pytest.mark.requirement("BOOK-007")
@pytest.mark.parametrize("language", ["dut", "NL", "n1", "n", ""])
async def test_the_database_refuses_a_language_of_a_book_that_is_no_code(
    postgres: PostgresDatabase, language: str
) -> None:
    with pytest.raises(IntegrityError):
        async with postgres.engine.begin() as connection:
            _ = await connection.execute(
                text(
                    "INSERT INTO books (id, title, language, added_at) "
                    "VALUES (gen_random_uuid(), 'T', :language, now())"
                ),
                {"language": language},
            )


@pytest.mark.requirement("BOOK-007")
@pytest.mark.parametrize(
    ("position", "language"), [(0, "dut"), (0, "NL"), (0, "n1"), (10, "nl"), (-1, "nl")]
)
async def test_the_database_refuses_an_account_language_that_is_no_code_or_no_place(
    postgres: PostgresDatabase, position: int, language: str
) -> None:
    async with postgres.begin() as work:
        _ = await work.accounts.add(ACCOUNT, PasswordHash("a hash"))

    with pytest.raises(IntegrityError):
        async with postgres.engine.begin() as connection:
            _ = await connection.execute(
                text(
                    "INSERT INTO account_book_languages (account_id, position, language) "
                    "VALUES (:account, :position, :language)"
                ),
                {"account": ACCOUNT.id, "position": position, "language": language},
            )


@pytest.mark.requirement("BOOK-007")
@pytest.mark.parametrize("language", ["dut", "NL", "n1", "n", ""])
async def test_the_database_refuses_an_app_language_that_is_no_code(
    postgres: PostgresDatabase, language: str
) -> None:
    async with postgres.begin() as work:
        _ = await work.accounts.add(ACCOUNT, PasswordHash("a hash"))

    with pytest.raises(IntegrityError):
        async with postgres.engine.begin() as connection:
            _ = await connection.execute(
                text("UPDATE accounts SET app_language = :language"), {"language": language}
            )


@pytest.mark.requirement("BOOK-007")
async def test_the_database_refuses_a_repeated_language_of_an_account(
    postgres: PostgresDatabase,
) -> None:
    async with postgres.begin() as work:
        _ = await work.accounts.add(ACCOUNT, PasswordHash("a hash"))

    with pytest.raises(IntegrityError):
        async with postgres.engine.begin() as connection:
            _ = await connection.execute(
                text(
                    "INSERT INTO account_book_languages (account_id, position, language) "
                    "VALUES (:account, :position, 'nl')"
                ),
                [{"account": ACCOUNT.id, "position": position} for position in (0, 1)],
            )
