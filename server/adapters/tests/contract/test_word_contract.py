"""What every implementation of the storage of unknown words does."""

from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from uuid import UUID

import pytest

from dogear_adapters.fakes import MemoryDatabase
from dogear_adapters.postgres.storage import PostgresDatabase
from dogear_application.ports import AskedWord, Database, PasswordHash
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
from dogear_domain.identifiers import (
    AccountId,
    AssessmentId,
    BookId,
    QuestionId,
    ReadingSessionId,
    ScanId,
    UnknownWordId,
)
from dogear_domain.language import Language
from dogear_domain.reading import (
    AwaitingSummary,
    CompletedWithoutSummary,
    Page,
    PageDigest,
    PageText,
    Reading,
    Scan,
)
from dogear_domain.words import Asking, NamedWords, RecordedWord, UnknownWord

NOW = datetime(2026, 3, 14, 16, 0, tzinfo=UTC)
DAY = date(2026, 3, 14)
MINUTE = timedelta(minutes=1)
ACCOUNT = Account(id=AccountId(UUID(int=1)), name=AccountName("Bookworm"), role="reader")
BOOK = Book(
    id=BookId(UUID(int=2)),
    title=BookTitle("The Fox and the Crow"),
    language=Language("en"),
    page_count=PageCount(48),
)
FIRST = ReadingSessionId(UUID(int=10))
SECOND = ReadingSessionId(UUID(int=11))
FLATTERY = UnknownWordId(UUID(int=21))
MORSEL = UnknownWordId(UUID(int=20))
NAMED = NamedWords(
    FIRST,
    (UnknownWord(FLATTERY, "flattery", "typed"), UnknownWord(MORSEL, "morsel", "underlined")),
    NOW + 25 * MINUTE,
)
KNEW_EVERY_WORD = NamedWords(SECOND, (), NOW + timedelta(days=1))
EXPLANATION = Explanation(MORSEL, "A small piece.", "a morsel of cheese", 12)
QUESTION = Question(
    QuestionId(UUID(int=30)),
    "What is a morsel?",
    ("a piece", "a song", "a hat"),
    0,
    "a morsel of cheese",
    12,
    "word",
    MORSEL,
)


def assessment(session: ReadingSessionId, number: int, question: Question) -> Assessment:
    return Assessment(
        id=AssessmentId(UUID(int=number)),
        session=session,
        findings=(),
        questions=(question,),
        origin=Origin(model=ModelId("model-a"), rubric=RubricVersion("assessment-3")),
        assessed_at=NOW + 30 * MINUTE,
    )


async def hand_in(database: Database, session: ReadingSessionId, start: datetime) -> None:
    stop = start + 20 * MINUTE
    async with database.begin() as work:
        reading = Reading(session, ACCOUNT.id, BOOK.id, start, day=DAY)
        assert await work.reading_sessions.add(reading)
        awaiting = AwaitingSummary(session, ACCOUNT.id, BOOK.id, start, stop, day=DAY)
        await work.reading_sessions.record_stop(awaiting)
        completed = CompletedWithoutSummary(
            session, ACCOUNT.id, BOOK.id, start, stop, completed_at=stop, day=DAY
        )
        await work.reading_sessions.record_completion(completed)


async def store_words(database: Database) -> None:
    async with database.begin() as work:
        assert await work.accounts.add(ACCOUNT, PasswordHash("a hash"))
        await work.books.add(BOOK, NOW, ACCOUNT.id)
    await hand_in(database, FIRST, NOW)
    await hand_in(database, SECOND, NOW + timedelta(days=1))
    async with database.begin() as work:
        await work.unknown_words.add(NAMED)
        await work.unknown_words.add(KNEW_EVERY_WORD)
        await work.assessments.record(
            replace(assessment(FIRST, 40, QUESTION), explanations=(EXPLANATION,))
        )
        again = replace(QUESTION, id=QuestionId(UUID(int=31)))
        await work.assessments.record(assessment(SECOND, 41, again))
        await work.assessments.add_answer(Answer(again.id, 0, NOW + timedelta(days=1)))


class UnknownWordContract:
    """The tests. A subclass supplies the ``database`` fixture."""

    @pytest.mark.requirement("WORD-001")
    async def test_the_words_of_a_reading_session_are_read_back_in_their_order(
        self, database: Database
    ) -> None:
        await store_words(database)

        async with database.begin() as work:
            found = await work.unknown_words.of_sessions([FIRST, SECOND])
            recorded = await work.unknown_words.of_reader(ACCOUNT.id)

        assert found == {FIRST: NAMED, SECOND: KNEW_EVERY_WORD}
        assert list(recorded) == [
            RecordedWord(
                word.id,
                word.text,
                word.way,
                FIRST,
                BOOK.id,
                BOOK.language,
                NAMED.named_at,
                NOW,
                DAY,
            )
            for word in NAMED.words
        ]

    @pytest.mark.requirement("WORD-003", "WORD-004")
    async def test_each_word_question_of_a_reader_is_an_asking(self, database: Database) -> None:
        await store_words(database)

        async with database.begin() as work:
            found = await work.unknown_words.askings(ACCOUNT.id)

        assert sorted(found, key=lambda asking: asking.started_at) == [
            Asking(MORSEL, FIRST, NOW, DAY, None),
            Asking(MORSEL, SECOND, NOW + timedelta(days=1), DAY, right=True),
        ]

    @pytest.mark.requirement("WORD-005")
    async def test_an_explanation_and_the_first_question_of_a_word_are_found(
        self, database: Database
    ) -> None:
        await store_words(database)

        async with database.begin() as work:
            explanations = await work.unknown_words.explanations([MORSEL, FLATTERY])
            questions = await work.unknown_words.questions_of([MORSEL, FLATTERY])
            asked = await work.unknown_words.asked_in(SECOND)
            stored = await work.assessments.of_session(FIRST)

        assert explanations == {MORSEL: EXPLANATION}
        assert questions == {MORSEL: QUESTION}
        assert asked == {
            MORSEL: AskedWord(MORSEL, "morsel", FIRST, BOOK.id, EXPLANATION.text),
        }
        assert stored == assessment(FIRST, 40, QUESTION)

    @pytest.mark.requirement("WORD-017")
    async def test_a_general_explanation_and_its_question_have_no_quote_and_no_page(
        self, database: Database
    ) -> None:
        general = Explanation(FLATTERY, "Sweet words.", "", None)
        question = replace(
            QUESTION, id=QuestionId(UUID(int=33)), word=FLATTERY, quote="", page=None
        )
        async with database.begin() as work:
            assert await work.accounts.add(ACCOUNT, PasswordHash("a hash"))
            await work.books.add(BOOK, NOW, ACCOUNT.id)
        await hand_in(database, FIRST, NOW)
        async with database.begin() as work:
            await work.unknown_words.add(NAMED)
            await work.assessments.record(
                replace(assessment(FIRST, 40, question), explanations=(general,))
            )

        async with database.begin() as work:
            explanations = await work.unknown_words.explanations([FLATTERY])
            questions = await work.unknown_words.questions_of([FLATTERY])
            recorded = await work.unknown_words.of_reader(ACCOUNT.id)

        assert explanations == {FLATTERY: general}
        assert explanations[FLATTERY].is_general
        assert questions == {FLATTERY: question}
        assert [word.text for word in recorded] == ["flattery", "morsel"]

    @pytest.mark.requirement("SES-007")
    async def test_a_deleted_reading_session_takes_its_words_along(
        self, database: Database
    ) -> None:
        await store_words(database)

        async with database.begin() as work:
            await work.reading_sessions.discard(FIRST)

        async with database.begin() as work:
            assert await work.unknown_words.of_reader(ACCOUNT.id) == []
            assert await work.unknown_words.askings(ACCOUNT.id) == []
            assert await work.unknown_words.explanations([MORSEL]) == {}
            assert await work.unknown_words.asked_in(SECOND) == {}
            kept = await work.assessments.of_session(SECOND)

        assert kept is not None
        assert [question.word for question in kept.questions] == [MORSEL]

    @pytest.mark.requirement("WORD-007", "SCAN-010")
    async def test_a_scan_keeps_its_underlined_words_until_it_is_removed(
        self, database: Database
    ) -> None:
        await store_words(database)
        page = Page(
            number=12,
            words=2,
            digest=PageDigest("a" * 64),
            text=PageText("A morsel."),
            framing="whole",
            legibility="clear",
        )
        stop = NOW + 20 * MINUTE
        scan = Scan(
            ScanId(UUID(int=50)),
            FIRST,
            stop,
            stop,
            stop,
            "model-p",
            (page,),
            underlined=("morsel",),
        )

        async with database.begin() as work:
            assert await work.pages.add(scan)
            stored = await work.pages.scan(scan.id)
            await work.pages.clear(scan.id)
            cleared = await work.pages.scan(scan.id)

        assert stored == scan
        assert cleared == replace(scan, pages=(), underlined=())

    @pytest.mark.requirement("WORD-013")
    async def test_a_near_match_is_read_back_and_is_the_word_from_then_on(
        self, database: Database
    ) -> None:
        near = Explanation(FLATTERY, "Sweet words.", "by the flattery", 12, "Flattery")
        question = replace(QUESTION, id=QuestionId(UUID(int=32)), word=FLATTERY)
        typed = replace(NAMED, words=(UnknownWord(FLATTERY, "flatery", "typed"),))
        async with database.begin() as work:
            assert await work.accounts.add(ACCOUNT, PasswordHash("a hash"))
            await work.books.add(BOOK, NOW, ACCOUNT.id)
        await hand_in(database, FIRST, NOW)
        async with database.begin() as work:
            await work.unknown_words.add(typed)
            await work.assessments.record(
                replace(assessment(FIRST, 40, question), explanations=(near,))
            )

        async with database.begin() as work:
            explanations = await work.unknown_words.explanations([FLATTERY])
            recorded = await work.unknown_words.of_reader(ACCOUNT.id)
            asked = await work.unknown_words.asked_in(FIRST)
            named = await work.unknown_words.named([FLATTERY])
            of_sessions = await work.unknown_words.of_sessions([FIRST])

        assert explanations == {FLATTERY: near}
        assert [word.text for word in recorded] == ["Flattery"]
        printed = AskedWord(FLATTERY, "Flattery", FIRST, BOOK.id, near.text)
        assert asked == {FLATTERY: printed}
        assert named == {FLATTERY: printed}
        assert of_sessions == {FIRST: typed}


class TestMemoryUnknownWords(UnknownWordContract):
    @pytest.fixture
    def database(self) -> Database:
        return MemoryDatabase()


class TestPostgresUnknownWords(UnknownWordContract):
    @pytest.fixture
    def database(self, postgres: PostgresDatabase) -> Database:
        return postgres
