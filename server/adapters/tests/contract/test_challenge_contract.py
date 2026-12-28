"""What every implementation of the storage of challenges does."""

import asyncio
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from uuid import UUID

import pytest

from dogear_adapters.fakes import MemoryDatabase
from dogear_adapters.postgres.storage import PostgresDatabase
from dogear_application.ports import (
    AskedWord,
    ChallengeQuestion,
    Database,
    PasswordHash,
    StoredChallenge,
)
from dogear_domain.accounts import Account, AccountName
from dogear_domain.assessment import (
    Answer,
    Assessment,
    Explanation,
    ModelId,
    Origin,
    Question,
    RubricVersion,
)
from dogear_domain.books import Book, BookTitle, PageCount
from dogear_domain.challenges import ChallengeAnswer, ChallengeOffer
from dogear_domain.identifiers import (
    AccountId,
    AssessmentId,
    BookId,
    ChallengeId,
    QuestionId,
    ReadingSessionId,
    UnknownWordId,
)
from dogear_domain.language import Language
from dogear_domain.reading import AwaitingSummary, CompletedWithoutSummary, Reading
from dogear_domain.words import Asking, NamedWords, UnknownWord

NOW = datetime(2026, 3, 14, 16, 0, tzinfo=UTC)
DAY = date(2026, 3, 14)
DAYS = timedelta(days=1)
ACCOUNT = Account(id=AccountId(UUID(int=1)), name=AccountName("Bookworm"), role="reader")
OTHER = Account(id=AccountId(UUID(int=3)), name=AccountName("Owl"), role="reader")
BOOK = Book(
    id=BookId(UUID(int=2)),
    title=BookTitle("The Fox and the Crow"),
    language=Language("en"),
    page_count=PageCount(48),
)
GONE = replace(BOOK, id=BookId(UUID(int=4)))
MORSEL = UnknownWordId(UUID(int=20))
FLATTERY = UnknownWordId(UUID(int=21))
WEEK = ChallengeOffer(
    ChallengeId(UUID(int=50)),
    ACCOUNT.id,
    "weekly_reading_time",
    NOW,
    DAY,
    target=125,
    usual=100,
)
SPEED = ChallengeOffer(
    ChallengeId(UUID(int=51)),
    ACCOUNT.id,
    "reading_speed",
    NOW + 7 * DAYS,
    DAY + 7 * DAYS,
    target=115,
    usual=100,
    book=BOOK.id,
)
CHECK = ChallengeOffer(
    ChallengeId(UUID(int=52)),
    ACCOUNT.id,
    "earlier_words",
    NOW + 14 * DAYS,
    DAY + 14 * DAYS,
    target=4,
)
QUESTIONS = tuple(
    Question(
        QuestionId(UUID(int=number)),
        f"What is a {text}?",
        ("a piece", "a song", "a hat"),
        0,
        f"a {text} of cheese",
        page,
        "word",
        word,
    )
    for number, word, text, page in ((31, MORSEL, "morsel", 12), (30, FLATTERY, "flattery", None))
)
ACCEPTED = ChallengeAnswer("accepted", NOW + 15 * DAYS, DAY + 15 * DAYS)
POSTPONED = ChallengeAnswer("postponed", NOW + 14 * DAYS, DAY + 14 * DAYS)


async def store_accounts(database: Database) -> None:
    async with database.begin() as work:
        for account in (ACCOUNT, OTHER):
            assert await work.accounts.add(account, PasswordHash("a hash"))
        await work.books.add(BOOK, NOW, ACCOUNT.id)
        await work.books.add(GONE, NOW, ACCOUNT.id)


async def offer(database: Database) -> None:
    await store_accounts(database)
    async with database.begin() as work:
        assert await work.challenges.add(WEEK, ())
        assert await work.challenges.add(SPEED, ())
        assert await work.challenges.add(CHECK, QUESTIONS)


class ChallengeContract:
    """The tests. A subclass supplies the ``database`` fixture."""

    @pytest.mark.requirement("CHAL-001")
    async def test_the_offers_of_a_reader_are_read_back(self, database: Database) -> None:
        await offer(database)

        async with database.begin() as work:
            found = await work.challenges.of_reader(ACCOUNT.id)
            newest = await work.challenges.newest(ACCOUNT.id)
            none = await work.challenges.newest(OTHER.id)
            one = await work.challenges.get(SPEED.id)
            unknown = await work.challenges.get(ChallengeId(UUID(int=9)))

        assert list(found) == [StoredChallenge(each) for each in (WEEK, SPEED, CHECK)]
        assert newest == StoredChallenge(CHECK)
        assert one == StoredChallenge(SPEED)
        assert (none, unknown) == (None, None)

    @pytest.mark.requirement("CHAL-010")
    async def test_a_second_offer_of_a_day_is_not_stored(self, database: Database) -> None:
        await offer(database)
        second = replace(WEEK, id=ChallengeId(UUID(int=60)))
        question = replace(QUESTIONS[0], id=QuestionId(UUID(int=61)))

        async with database.begin() as work:
            assert not await work.challenges.add(second, (question,))

        async with database.begin() as work:
            assert await work.challenges.get(second.id) is None
            assert await work.challenges.questions_of([second.id]) == {}

    @pytest.mark.requirement("CHAL-002")
    async def test_the_answers_of_an_offer_come_back_in_their_order(
        self, database: Database
    ) -> None:
        await offer(database)

        async with database.begin() as work:
            await work.challenges.add_answer(CHECK.id, ACCEPTED)
            await work.challenges.add_answer(CHECK.id, POSTPONED)

        async with database.begin() as work:
            found = await work.challenges.get(CHECK.id)
            newest = await work.challenges.newest(ACCOUNT.id)
            of_reader = await work.challenges.of_reader(ACCOUNT.id)

        expected = StoredChallenge(CHECK, (POSTPONED, ACCEPTED))
        assert found == newest == of_reader[-1] == expected

    @pytest.mark.requirement("CHAL-012")
    async def test_the_questions_of_a_challenge_keep_their_order_and_their_first_answer(
        self, database: Database
    ) -> None:
        await offer(database)
        first = Answer(QUESTIONS[1].id, 1, NOW + 15 * DAYS)

        async with database.begin() as work:
            await work.challenges.add_question_answer(first)
            await work.challenges.add_question_answer(replace(first, option=2))

        async with database.begin() as work:
            found = await work.challenges.questions_of([WEEK.id, CHECK.id])

        assert found == {
            CHECK.id: [ChallengeQuestion(QUESTIONS[0]), ChallengeQuestion(QUESTIONS[1], first)]
        }

    @pytest.mark.requirement("WORD-017")
    async def test_a_question_without_a_quote_is_read_back(self, database: Database) -> None:
        await store_accounts(database)
        general = tuple(replace(question, quote="", page=None) for question in QUESTIONS)
        async with database.begin() as work:
            assert await work.challenges.add(CHECK, general)

        async with database.begin() as work:
            found = await work.challenges.questions_of([CHECK.id])

        assert [each.question for each in found[CHECK.id]] == list(general)

    @pytest.mark.requirement("CHAL-002")
    async def test_two_answers_of_one_challenge_wait_for_each_other(
        self, database: Database
    ) -> None:
        await offer(database)
        order: list[str] = []
        held = asyncio.Event()

        async def first() -> None:
            async with database.begin() as work:
                _ = await work.challenges.get(CHECK.id)
                held.set()
                await asyncio.sleep(0.2)
                await work.challenges.add_answer(CHECK.id, ACCEPTED)
                order.append("first")

        async def second() -> StoredChallenge | None:
            _ = await held.wait()
            async with database.begin() as work:
                found = await work.challenges.get(CHECK.id)
                order.append("second")
                return found

        if isinstance(database, MemoryDatabase):
            pytest.skip("one unit of work runs at a time in a test")
        _, found = await asyncio.gather(first(), second())

        assert order == ["first", "second"]
        assert found == StoredChallenge(CHECK, (ACCEPTED,))

    @pytest.mark.requirement("WORD-003", "WORD-004")
    async def test_an_answered_question_of_a_challenge_is_an_asking(
        self, database: Database
    ) -> None:
        await offer(database)
        session = ReadingSessionId(UUID(int=10))
        await name_words(database, session, BOOK.id, (MORSEL, "morsel"), (FLATTERY, "flattery"))
        at = NOW + 15 * DAYS

        async with database.begin() as work:
            await work.challenges.add_question_answer(Answer(QUESTIONS[0].id, 0, at))
            found = await work.unknown_words.askings(ACCOUNT.id)
            of_other = await work.unknown_words.askings(OTHER.id)

        assert list(found) == [Asking(MORSEL, CHECK.id, at, at.date(), right=True)]
        assert list(of_other) == []

    @pytest.mark.requirement("CHAL-012", "BOOK-017")
    async def test_the_words_of_the_questions_are_found_while_their_book_is_stored(
        self, database: Database
    ) -> None:
        await offer(database)
        kept = ReadingSessionId(UUID(int=10))
        deleted = ReadingSessionId(UUID(int=11))
        await name_words(database, kept, BOOK.id, (MORSEL, "morsel"))
        await name_words(database, deleted, GONE.id, (FLATTERY, "flattery"))
        explanation = Explanation(MORSEL, "A small piece.", "a morsel of cheese", 12)
        async with database.begin() as work:
            await work.assessments.record(
                Assessment(
                    id=AssessmentId(UUID(int=40)),
                    session=kept,
                    findings=(),
                    questions=(replace(QUESTIONS[0], id=QuestionId(UUID(int=70))),),
                    origin=Origin(ModelId("model-a"), RubricVersion("assessment-3")),
                    assessed_at=NOW,
                    explanations=(explanation,),
                )
            )
            await work.reading_sessions.discard(deleted)

        async with database.begin() as work:
            found = await work.unknown_words.named([MORSEL, FLATTERY])
            stored = await work.challenges.questions_of([CHECK.id])

        assert found == {MORSEL: AskedWord(MORSEL, "morsel", kept, BOOK.id, explanation.text)}
        assert [each.question.id for each in stored[CHECK.id]] == [each.id for each in QUESTIONS]


async def name_words(
    database: Database,
    session: ReadingSessionId,
    book: BookId,
    *words: tuple[UnknownWordId, str],
) -> None:
    stop = NOW + timedelta(minutes=20)
    async with database.begin() as work:
        reading = Reading(session, ACCOUNT.id, book, NOW, day=DAY)
        assert await work.reading_sessions.add(reading)
        awaiting = AwaitingSummary(session, ACCOUNT.id, book, NOW, stop, day=DAY)
        await work.reading_sessions.record_stop(awaiting)
        completed = CompletedWithoutSummary(
            session, ACCOUNT.id, book, NOW, stop, completed_at=stop, day=DAY
        )
        await work.reading_sessions.record_completion(completed)
        named = tuple(UnknownWord(word, text, "typed") for word, text in words)
        await work.unknown_words.add(NamedWords(session, named, stop))


class TestMemoryChallenges(ChallengeContract):
    @pytest.fixture
    def database(self) -> Database:
        return MemoryDatabase()


class TestPostgresChallenges(ChallengeContract):
    @pytest.fixture
    def database(self, postgres: PostgresDatabase) -> Database:
        return postgres
