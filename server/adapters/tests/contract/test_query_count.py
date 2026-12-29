"""The number of queries of a use case that reads every reading session of an account."""

from collections.abc import Awaitable, Callable, Sequence
from dataclasses import replace
from datetime import UTC, date, datetime, time, timedelta
from functools import partial
from uuid import UUID

import pytest
from sqlalchemy import Engine, event

from dogear_adapters.fakes import FixedClock, ScriptedHardWordFinder, SequentialIdentifiers
from dogear_adapters.postgres.storage import PostgresDatabase
from dogear_application.bookmarks import BookmarkUseCases
from dogear_application.challenges import ChallengeUseCases, ChallengeView
from dogear_application.ports import Ages, PasswordHash, RetellerRejection
from dogear_application.reading import (
    HouseholdReadingSessionUseCases,
    ReadingSessionView,
    view_of,
)
from dogear_application.rewards import RewardUseCases, ThemeUseCases
from dogear_application.statistics import HouseholdReadingUseCases, StatisticsUseCases
from dogear_application.words import WordUseCases
from dogear_derived.challenges import may_be_due
from dogear_derived.streak import Streak
from dogear_domain.accounts import Account, AccountName, Theme, ThemePurchase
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
from dogear_domain.challenges import ChallengeAnswer, ChallengeKind, ChallengeOffer
from dogear_domain.identifiers import (
    AccountId,
    AssessmentId,
    BookId,
    ChallengeId,
    QuestionId,
    ReadingSessionId,
    ScanId,
    UnknownWordId,
)
from dogear_domain.language import Language
from dogear_domain.reading import (
    AwaitingSummary,
    CompletedWithoutSummary,
    FinishedBook,
    NoteContent,
    Page,
    PageDigest,
    PageText,
    Pause,
    Reading,
    Retelling,
    Scan,
)
from dogear_domain.rejection import Rejected
from dogear_domain.words import NamedWords, UnknownWord

NOW = datetime(2026, 3, 14, 16, 0, tzinfo=UTC)
ACCOUNT = Account(id=AccountId(UUID(int=1)), name=AccountName("Bookworm"), role="reader")
BOOK = Book(
    id=BookId(UUID(int=2)),
    title=BookTitle("The Fox and the Crow"),
    language=Language("en"),
    page_count=PageCount(48),
)


async def store(database: PostgresDatabase, numbers: range) -> None:
    """Handed-in reading sessions of 20 minutes, two on each day, each with a photo of a page."""
    async with database.begin() as work:
        for number in numbers:
            session = ReadingSessionId(UUID(int=100 + number))
            day = date(2026, 1, 1) + timedelta(days=number // 2)
            start = NOW + timedelta(hours=number)
            stop = start + timedelta(minutes=20)
            reading = Reading(session, ACCOUNT.id, BOOK.id, start, day=day)
            assert await work.reading_sessions.add(reading)
            awaiting = AwaitingSummary(session, ACCOUNT.id, BOOK.id, start, stop, day=day)
            await work.reading_sessions.record_stop(awaiting)
            completed = CompletedWithoutSummary(
                session, ACCOUNT.id, BOOK.id, start, stop, completed_at=stop, day=day
            )
            await work.reading_sessions.record_completion(completed)
            await work.assessments.enqueue(session, stop)
            page = Page(
                number=12,
                words=250,
                digest=PageDigest(f"{number:064}"),
                text=PageText("A fox."),
                framing="whole",
                legibility="clear",
            )
            scan = Scan(
                ScanId(UUID(int=1000 + number)), session, stop, stop, stop, "model-p", (page,)
            )
            assert await work.pages.add(replace(scan, handed_in_at=stop))


async def queries_of_the_balance(database: PostgresDatabase) -> tuple[int, int]:
    """The queries that the balance takes, and the balance."""
    statements: list[str] = []

    def record(_connection: object, _cursor: object, statement: str, *_: object) -> None:
        statements.append(statement)

    event.listen(Engine, "before_cursor_execute", record)
    try:
        points = await RewardUseCases(database).balance(ACCOUNT)
    finally:
        event.remove(Engine, "before_cursor_execute", record)
    return len(statements), points


@pytest.mark.requirement("SCORE-005")
async def test_the_balance_takes_as_many_queries_for_thirty_reading_sessions_as_for_three(
    postgres: PostgresDatabase,
) -> None:
    async with postgres.begin() as work:
        assert await work.accounts.add(ACCOUNT, PasswordHash("a hash"))
        await work.books.add(BOOK, NOW, ACCOUNT.id)
    await store(postgres, range(3))
    few, points_of_few = await queries_of_the_balance(postgres)

    await store(postgres, range(3, 30))
    many, points_of_many = await queries_of_the_balance(postgres)

    assert 0 < points_of_few < points_of_many
    assert few == many


class NoReteller:
    """Listing bookmarks writes no retelling."""

    async def retell(
        self, language: Language, notes: Sequence[NoteContent], ages: Ages | None = None
    ) -> Retelling | Rejected[RetellerRejection]:
        raise AssertionError(language, notes, ages)


async def queries_of[Found](use_case: Callable[[], Awaitable[Found]]) -> tuple[int, Found]:
    """The queries that a use case takes, and what it answers."""
    statements: list[str] = []

    def record(_connection: object, _cursor: object, statement: str, *_: object) -> None:
        statements.append(statement)

    event.listen(Engine, "before_cursor_execute", record)
    try:
        found = await use_case()
    finally:
        event.remove(Engine, "before_cursor_execute", record)
    return len(statements), found


@pytest.mark.requirement("STREAK-001")
async def test_the_standing_takes_as_many_queries_for_thirty_reading_sessions_as_for_three(
    postgres: PostgresDatabase,
) -> None:
    async with postgres.begin() as work:
        assert await work.accounts.add(ACCOUNT, PasswordHash("a hash"))
    standing = partial(RewardUseCases(postgres).standing, ACCOUNT)
    book = await add_book(postgres, 0)
    for number in range(3):
        await read_on_a_day(postgres, book, number)
    few, of_few = await queries_of(standing)

    for number in range(3, 30):
        await read_on_a_day(postgres, book, number)
    many, of_many = await queries_of(standing)

    assert of_few.streak == Streak(3, date(2026, 1, 3))
    assert of_many.streak == Streak(30, date(2026, 1, 30))
    assert few == many


async def add_book(database: PostgresDatabase, number: int) -> BookId:
    book = replace(BOOK, id=BookId(UUID(int=2000 + number)))
    async with database.begin() as work:
        await work.books.add(book, NOW, ACCOUNT.id)
    return book.id


async def read_on_a_day(database: PostgresDatabase, book: BookId, number: int) -> None:
    """The book, read for 20 minutes on the day after that of the number before.

    Its page holds words enough that ten such reading sessions tell a speed.
    """
    session = ReadingSessionId(UUID(int=3000 + number))
    day = date(2026, 1, 1) + timedelta(days=number)
    start = NOW + timedelta(days=number)
    stop = start + timedelta(minutes=20)
    page = Page(
        number=12,
        words=2000,
        digest=PageDigest(f"{number:064}"),
        text=PageText("A fox."),
        framing="whole",
        legibility="clear",
    )
    scan = Scan(ScanId(UUID(int=4000 + number)), session, stop, stop, stop, "model-p", (page,))
    async with database.begin() as work:
        reading = Reading(session, ACCOUNT.id, book, start, day=day)
        assert await work.reading_sessions.add(reading)
        awaiting = AwaitingSummary(session, ACCOUNT.id, book, start, stop, day=day)
        await work.reading_sessions.record_stop(awaiting)
        completed = CompletedWithoutSummary(
            session, ACCOUNT.id, book, start, stop, completed_at=stop, day=day
        )
        await work.reading_sessions.record_completion(completed)
        assert await work.pages.add(replace(scan, handed_in_at=stop))


@pytest.mark.requirement("STAT-004")
async def test_the_statistics_over_time_of_thirty_reading_sessions_take_as_many_queries_as_of_three(
    postgres: PostgresDatabase,
) -> None:
    async with postgres.begin() as work:
        assert await work.accounts.add(ACCOUNT, PasswordHash("a hash"))
    over_time = partial(StatisticsUseCases(postgres).over_time, ACCOUNT)
    book = await add_book(postgres, 0)
    for number in range(3):
        await read_on_a_day(postgres, book, number)
    few, of_few = await queries_of(over_time)

    for number in range(3, 30):
        await read_on_a_day(postgres, book, number)
    many, of_many = await queries_of(over_time)

    assert (len(of_few), len(of_many)) == (3, 30)
    assert few == many


async def read_a_word(database: PostgresDatabase, book: BookId, number: int) -> None:
    """As `read_on_a_day`, with a word named, explained and asked, and the one before it again."""
    await read_on_a_day(database, book, number)
    session = ReadingSessionId(UUID(int=3000 + number))
    word = UnknownWordId(UUID(int=5000 + number))
    at = NOW + timedelta(days=number, minutes=20)
    question = Question(
        QuestionId(UUID(int=6000 + number)),
        "What?",
        ("a", "b", "c"),
        0,
        "A fox.",
        12,
        "word",
        word,
    )
    asked = [question]
    if number:
        before = UnknownWordId(UUID(int=4999 + number))
        asked.append(replace(question, id=QuestionId(UUID(int=7000 + number)), word=before))
    async with database.begin() as work:
        named = UnknownWord(word, f"word{number}", "typed")
        await work.unknown_words.add(NamedWords(session, (named,), at))
        await work.assessments.record(
            Assessment(
                id=AssessmentId(UUID(int=8000 + number)),
                session=session,
                findings=(),
                questions=tuple(asked),
                origin=Origin(ModelId("model-a"), RubricVersion("assessment-3")),
                assessed_at=at,
                explanations=(Explanation(word, "A word.", "A fox.", 12),),
            )
        )


@pytest.mark.requirement("WORD-008", "SCORE-005", "STAT-004")
async def test_the_words_of_thirty_reading_sessions_take_as_many_queries_as_those_of_three(
    postgres: PostgresDatabase,
) -> None:
    async with postgres.begin() as work:
        assert await work.accounts.add(ACCOUNT, PasswordHash("a hash"))
    words = WordUseCases(postgres, ScriptedHardWordFinder(), FixedClock(NOW))
    collection = partial(words.collection, ACCOUNT.id)
    over_time = partial(StatisticsUseCases(postgres).over_time, ACCOUNT)
    balance = partial(RewardUseCases(postgres).balance, ACCOUNT)
    book = await add_book(postgres, 0)

    async def queries() -> tuple[int, int, int]:
        of_collection, found = await queries_of(collection)
        of_statistics, sessions = await queries_of(over_time)
        of_balance, _ = await queries_of(balance)
        assert found.total == len(sessions)
        return of_collection, of_statistics, of_balance

    for number in range(3):
        await read_a_word(postgres, book, number)
    few = await queries()

    for number in range(3, 30):
        await read_a_word(postgres, book, number)

    assert await queries() == few


@pytest.mark.requirement("SES-016")
async def test_the_book_numbers_of_thirty_reading_sessions_take_as_many_queries_as_those_of_three(
    postgres: PostgresDatabase,
) -> None:
    async with postgres.begin() as work:
        assert await work.accounts.add(ACCOUNT, PasswordHash("a hash"))
    statistics = StatisticsUseCases(postgres)

    async def queries(numbers: range) -> tuple[int, int, int]:
        """A book with these reading sessions, asked for its progress and then finished.

        Returns the queries of the book progress, those of the finished books, and the
        number of finished books.
        """
        book = await add_book(postgres, numbers.start)
        for number in numbers:
            await read_a_word(postgres, book, number)
        of_progress, progress = await queries_of(partial(statistics.book_progress, ACCOUNT, book))
        assert not isinstance(progress, Rejected)
        assert progress[0].value == len(numbers)
        async with postgres.begin() as work:
            at = NOW + timedelta(days=numbers.stop)
            await work.pages.finish(FinishedBook(ACCOUNT.id, book, at))
        of_finished, found = await queries_of(partial(statistics.finished_books, ACCOUNT))
        return of_progress, of_finished, len(found)

    # An earlier reading session of a book that is not asked about tells the speed too. Without
    # a day between them, its pages take queries of their own. Both measures have such a one,
    # so they compare.
    await read_a_word(postgres, await add_book(postgres, 100), 0)
    few = await queries(range(2, 5))
    for numbers in (range(5, 6), range(6, 7), range(7, 8), range(8, 9)):
        _ = await queries(numbers)
    many = await queries(range(10, 33))

    assert (few[2], many[2]) == (1, 6)
    assert few[:2] == many[:2]


@pytest.mark.requirement("ACC-012", "STAT-015", "STAT-018")
async def test_the_reading_sessions_and_books_of_a_reader_take_as_many_queries_for_thirty_as_three(
    postgres: PostgresDatabase,
) -> None:
    parent = Account(id=AccountId(UUID(int=9)), name=AccountName("Parent"), role="parent")
    async with postgres.begin() as work:
        assert await work.accounts.add(ACCOUNT, PasswordHash("a hash"))
        assert await work.accounts.add(parent, PasswordHash("a hash"))
    household = HouseholdReadingUseCases(postgres)
    first = await add_book(postgres, 0)
    of_all = (
        partial(household.reading_sessions, parent, ACCOUNT.id),
        partial(household.books, parent, ACCOUNT.id),
    )
    of_first = (partial(household.reading_sessions, parent, ACCOUNT.id, book=first),)

    async def taken(reads: Sequence[Callable[[], Awaitable[object]]]) -> list[int]:
        found = [await statements_of(read) for read in reads]
        for statement in (statement for each in found for statement in each):
            assert statement.startswith("SELECT")
            assert " FOR UPDATE" not in statement
            assert " FOR SHARE" not in statement
        return [len(each) for each in found]

    # Three reading sessions of one finished book: two handed in, and with the second of
    # them one that is not.
    await read_a_word(postgres, first, 2)
    await read_with_pauses(postgres, first, 3)
    async with postgres.begin() as work:
        await work.pages.finish(FinishedBook(ACCOUNT.id, first, NOW + timedelta(days=100)))
    few = await taken(of_all)

    # An earlier reading session of a book that is not asked about tells the speed too. Its
    # pages take queries of their own. Both measures of one book have such a one, so they
    # compare.
    books = [first, *[await add_book(postgres, number) for number in range(1, 5)]]
    await read_a_word(postgres, books[1], 0)
    few_of_first = await taken(of_first)

    for number in range(5, 30):
        await read_a_word(postgres, books[number % 5], number)
    for number in range(30, 34):
        await read_with_pauses(postgres, books[number % 5], number)

    assert await taken(of_all) == few
    assert await taken(of_first) == few_of_first


def drawn(after: int, *, is_drawn: bool = True) -> int:
    """The first day from this one on, counted from 1 January 2026, that is drawn or is not."""
    first = date(2026, 1, 1)
    return next(
        number
        for number in range(after, after + 100)
        if may_be_due(ACCOUNT.id, first + timedelta(days=number), None, ()) == is_drawn
    )


async def queries_of_the_day(
    database: PostgresDatabase, number: int
) -> tuple[list[str], ChallengeView | None]:
    """The statements that the challenge of a day takes, and the challenge."""
    day = date(2026, 1, 1) + timedelta(days=number)
    use_cases = ChallengeUseCases(
        database,
        FixedClock(datetime.combine(day, time(12), UTC)),
        # Each day has identifiers of its own.
        SequentialIdentifiers(10**6 + number * 100),
    )
    statements: list[str] = []

    def record(_connection: object, _cursor: object, statement: str, *_: object) -> None:
        statements.append(statement)

    event.listen(Engine, "before_cursor_execute", record)
    try:
        found = await use_cases.of_day(ACCOUNT, day)
    finally:
        event.remove(Engine, "before_cursor_execute", record)
    return statements, found


def of_tables(statements: Sequence[str]) -> tuple[int, int]:
    """How many of the statements read challenges, and how many read reading sessions."""
    return (
        sum("FROM challenges" in each for each in statements),
        sum("FROM reading_sessions" in each for each in statements),
    )


@pytest.mark.requirement("CHAL-003")
async def test_a_day_without_a_challenge_due_takes_one_query_and_reads_no_reading_session(
    postgres: PostgresDatabase,
) -> None:
    async with postgres.begin() as work:
        assert await work.accounts.add(ACCOUNT, PasswordHash("a hash"))
    book = await add_book(postgres, 0)
    await read_on_a_day(postgres, book, 0)

    statements, found = await queries_of_the_day(postgres, drawn(10, is_drawn=False))
    assert (len(statements), of_tables(statements), found) == (1, (1, 0), None)

    offered_on = drawn(10)
    async with postgres.begin() as work:
        day = date(2026, 1, 1) + timedelta(days=offered_on)
        offer = ChallengeOffer(
            ChallengeId(UUID(int=9000)), ACCOUNT.id, "weekly_reading_time", NOW, day, 30
        )
        assert await work.challenges.add(offer, ())
        await work.challenges.add_answer(offer.id, ChallengeAnswer("skipped", NOW, day))

    # Also a drawn day, within seven of the last offer.
    soon = next(
        number
        for number in range(offered_on + 1, offered_on + 7)
        if may_be_due(ACCOUNT.id, date(2026, 1, 1) + timedelta(days=number), None, ())
    )
    statements, found = await queries_of_the_day(postgres, soon)
    assert (len(statements), of_tables(statements), found) == (1, (1, 0), None)


@pytest.mark.requirement("CHAL-010")
async def test_an_offer_and_a_run_take_as_many_queries_for_thirty_reading_sessions_as_for_three(
    postgres: PostgresDatabase,
) -> None:
    async with postgres.begin() as work:
        assert await work.accounts.add(ACCOUNT, PasswordHash("a hash"))
    book = await add_book(postgres, 0)

    async def offer_and_run(on: int) -> tuple[int, int]:
        offering, found = await queries_of_the_day(postgres, on)
        assert found is not None
        day = date(2026, 1, 1) + timedelta(days=on)
        async with postgres.begin() as work:
            await work.challenges.add_answer(
                found.offer.id,
                ChallengeAnswer("accepted", datetime.combine(day, time(12), UTC), day),
            )
        running, told = await queries_of_the_day(postgres, on + 1)
        assert told is not None
        assert told.state == "accepted"
        return len(offering), len(running)

    for number in range(3):
        await read_on_a_day(postgres, book, number)
    few = await offer_and_run(drawn(12))
    async with postgres.begin() as work:
        first = await work.challenges.newest(ACCOUNT.id)
    for number in range(3, 30):
        await read_on_a_day(postgres, book, number)

    assert first is not None
    assert await offer_and_run(drawn(31)) == few


@pytest.mark.requirement("SCORE-005")
async def test_the_balance_takes_as_many_queries_for_ten_challenges_as_for_one(
    postgres: PostgresDatabase,
) -> None:
    async with postgres.begin() as work:
        assert await work.accounts.add(ACCOUNT, PasswordHash("a hash"))
    book = await add_book(postgres, 0)
    for number in range(3):
        await read_on_a_day(postgres, book, number)
    balance = partial(RewardUseCases(postgres).balance, ACCOUNT)

    async def challenge(number: int) -> None:
        day = date(2026, 2, 1) + timedelta(days=number)
        kind: ChallengeKind = "earlier_words" if number % 2 else "weekly_reading_time"
        offer = ChallengeOffer(ChallengeId(UUID(int=9000 + number)), ACCOUNT.id, kind, NOW, day, 30)
        question = Question(
            QuestionId(UUID(int=9500 + number)), "What?", ("a", "b", "c"), 0, "A fox.", 12, "word"
        )
        async with postgres.begin() as work:
            assert await work.challenges.add(offer, (question,))
            await work.challenges.add_answer(offer.id, ChallengeAnswer("accepted", NOW, day))

    await challenge(0)
    few, _ = await queries_of(balance)
    for number in range(1, 10):
        await challenge(number)
    many, _ = await queries_of(balance)

    assert few == many


@pytest.mark.requirement("SCORE-005")
async def test_the_balance_takes_as_many_queries_for_three_purchases_as_for_one(
    postgres: PostgresDatabase,
) -> None:
    async with postgres.begin() as work:
        assert await work.accounts.add(ACCOUNT, PasswordHash("a hash"))
    balance = partial(RewardUseCases(postgres).balance, ACCOUNT)

    async def buy(theme: Theme) -> None:
        async with postgres.begin() as work:
            await work.purchases.add(ThemePurchase(ACCOUNT.id, theme, 700, NOW))

    await buy("meadow")
    one, _ = await queries_of(balance)
    await buy("deep_sea")
    await buy("strawberry")
    three, _ = await queries_of(balance)

    assert one == three


async def finish_a_book_and_meet_a_challenge(database: PostgresDatabase, number: int) -> None:
    """Also a finished book and a challenge that was accepted and met, each of its own."""
    book = await add_book(database, 100 + number)
    day = date(2026, 2, 1) + timedelta(days=number)
    offer = ChallengeOffer(
        ChallengeId(UUID(int=9000 + number)), ACCOUNT.id, "earlier_words", NOW, day, target=1
    )
    question = Question(
        QuestionId(UUID(int=9500 + number)), "What?", ("a", "b", "c"), 0, "A fox.", 12, "word"
    )
    async with database.begin() as work:
        await work.pages.finish(FinishedBook(ACCOUNT.id, book, NOW))
        assert await work.challenges.add(offer, (question,))
        await work.challenges.add_answer(offer.id, ChallengeAnswer("accepted", NOW, day))
        await work.challenges.add_question_answer(Answer(question.id, 0, NOW))


@pytest.mark.requirement("THEME-005", "THEME-006")
async def test_the_themes_and_a_purchase_take_as_many_queries_however_much_was_read(
    postgres: PostgresDatabase,
) -> None:
    async with postgres.begin() as work:
        assert await work.accounts.add(ACCOUNT, PasswordHash("a hash"))
    book = await add_book(postgres, 0)
    use_cases = ThemeUseCases(postgres, FixedClock(NOW))
    themes = partial(use_cases.of_account, ACCOUNT)
    # A price that no theme has: the purchase is refused after every read of one.
    purchase = partial(use_cases.buy, ACCOUNT, "meadow", 1)

    for number in range(3):
        await read_on_a_day(postgres, book, number)
    await finish_a_book_and_meet_a_challenge(postgres, 0)
    few, _ = await queries_of(themes)
    few_to_buy, _ = await queries_of(purchase)

    for number in range(3, 30):
        await read_on_a_day(postgres, book, number)
    for number in range(1, 10):
        await finish_a_book_and_meet_a_challenge(postgres, number)
    many, found = await queries_of(themes)
    many_to_buy, refused = await queries_of(purchase)

    assert [each.condition.reached for each in found.themes if each.condition] == [30, 10, 10]
    assert refused == Rejected("theme_not_for_sale")
    assert (few, few_to_buy) == (many, many_to_buy)


async def read_with_pauses(database: PostgresDatabase, book: BookId, number: int) -> None:
    """A handed-in and an unfinished reading session with a pause, on a day of their own."""
    day = date(2026, 1, 1) + timedelta(days=number)
    start = NOW + timedelta(days=number)
    pause = Pause(start + timedelta(minutes=10), start + timedelta(minutes=15), day)
    stop = start + timedelta(minutes=25)
    async with database.begin() as work:
        for place in (0, 1):
            session = ReadingSessionId(UUID(int=5000 + 2 * number + place))
            reading = Reading(session, ACCOUNT.id, book, start, day=day)
            assert await work.reading_sessions.add(reading)
            paused = AwaitingSummary(
                session, ACCOUNT.id, book, start, stop, day=day, pauses=(pause,)
            )
            await work.reading_sessions.record_timer(paused)
            if place == 0:
                await work.reading_sessions.record_completion(
                    CompletedWithoutSummary(
                        session,
                        ACCOUNT.id,
                        book,
                        start,
                        stop,
                        completed_at=stop,
                        day=day,
                        pauses=(pause,),
                    )
                )


@pytest.mark.requirement("SCORE-005", "STAT-012")
async def test_thirty_reading_sessions_with_pauses_take_as_many_queries_as_three(
    postgres: PostgresDatabase,
) -> None:
    async with postgres.begin() as work:
        assert await work.accounts.add(ACCOUNT, PasswordHash("a hash"))
    book = await add_book(postgres, 0)
    statistics = StatisticsUseCases(postgres)
    reads = (
        partial(RewardUseCases(postgres).balance, ACCOUNT),
        partial(statistics.over_time, ACCOUNT),
        partial(statistics.days_over_time, ACCOUNT),
    )
    for number in range(3):
        await read_with_pauses(postgres, book, number)
    few = [(await queries_of(read))[0] for read in reads]

    for number in range(3, 30):
        await read_with_pauses(postgres, book, number)
    many = [(await queries_of(read))[0] for read in reads]

    assert len(await statistics.days_over_time(ACCOUNT)) == 30
    assert few == many


@pytest.mark.requirement("THEME-007")
async def test_choosing_light_reads_no_reading_session(postgres: PostgresDatabase) -> None:
    async with postgres.begin() as work:
        assert await work.accounts.add(ACCOUNT, PasswordHash("a hash"))
    use_cases = ThemeUseCases(postgres, FixedClock(NOW))

    statements, chosen = await queries_of(partial(use_cases.choose, ACCOUNT, "light"))

    assert statements == 1
    assert chosen == replace(ACCOUNT, theme="light")


@pytest.mark.requirement("WORD-005")
async def test_the_explanations_of_two_word_questions_take_as_many_queries_as_that_of_one(
    postgres: PostgresDatabase,
) -> None:
    async with postgres.begin() as work:
        assert await work.accounts.add(ACCOUNT, PasswordHash("a hash"))
    book = await add_book(postgres, 0)
    for number in range(3):
        await read_a_word(postgres, book, number)

    async def view(number: int) -> ReadingSessionView:
        async with postgres.begin() as work:
            session = await work.reading_sessions.read(ReadingSessionId(UUID(int=3000 + number)))
            assert session is not None
            return await view_of(work, session)

    of_one, first = await queries_of(partial(view, 0))
    of_two, second = await queries_of(partial(view, 1))

    assert (len(first.words), len(second.words)) == (1, 2)
    assert of_one == of_two


@pytest.mark.requirement("SCORE-007")
async def test_the_bookmarks_of_twelve_days_in_a_row_take_as_many_queries_as_those_of_three(
    postgres: PostgresDatabase,
) -> None:
    async with postgres.begin() as work:
        assert await work.accounts.add(ACCOUNT, PasswordHash("a hash"))
    of_reader = partial(BookmarkUseCases(postgres, NoReteller()).of_reader, ACCOUNT.id)

    async def read_two_days(number: int) -> None:
        """A book of its own, so the day before a bookmark holds no bookmark."""
        book = await add_book(postgres, number)
        await read_on_a_day(postgres, book, 2 * number)
        await read_on_a_day(postgres, book, 2 * number + 1)

    for number in range(3):
        await read_two_days(number)
    few, found_few = await queries_of(of_reader)

    for number in range(3, 12):
        await read_two_days(number)
    many, found_many = await queries_of(of_reader)

    assert (len(found_few), len(found_many)) == (3, 12)
    assert few == many


async def statements_of(use_case: Callable[[], Awaitable[object]]) -> list[str]:
    """The statements that a use case takes."""
    statements: list[str] = []

    def record(_connection: object, _cursor: object, statement: str, *_: object) -> None:
        statements.append(statement)

    event.listen(Engine, "before_cursor_execute", record)
    try:
        _ = await use_case()
    finally:
        event.remove(Engine, "before_cursor_execute", record)
    return statements


async def name_words(database: PostgresDatabase, number: int, count: int) -> None:
    """This many words named, explained and asked in the reading session of `read_on_a_day`."""
    session = ReadingSessionId(UUID(int=3000 + number))
    at = NOW + timedelta(days=number, minutes=20)
    words = [UnknownWordId(UUID(int=20 * number + place)) for place in range(count)]
    questions = tuple(
        Question(
            QuestionId(UUID(int=10**6 + word.int)),
            "What?",
            ("a", "b", "c"),
            0,
            "A fox.",
            12,
            "word",
            word,
        )
        for word in words
    )
    async with database.begin() as work:
        named = tuple(UnknownWord(word, f"word{word.int}", "typed") for word in words)
        await work.unknown_words.add(NamedWords(session, named, at))
        await work.assessments.record(
            Assessment(
                id=AssessmentId(UUID(int=10**7 + number)),
                session=session,
                findings=(),
                questions=questions,
                origin=Origin(ModelId("model-a"), RubricVersion("assessment-3")),
                assessed_at=at,
                explanations=tuple(Explanation(word, "A word.", "A fox.", 12) for word in words),
            )
        )


@pytest.mark.requirement("ACC-012", "SES-021")
async def test_a_reading_session_for_a_parent_only_reads_with_as_many_queries_for_more_of_it(
    postgres: PostgresDatabase,
) -> None:
    parent = Account(id=AccountId(UUID(int=9001)), name=AccountName("Parent"), role="parent")
    async with postgres.begin() as work:
        assert await work.accounts.add(ACCOUNT, PasswordHash("a hash"))
        assert await work.accounts.add(parent, PasswordHash("a hash"))
    book = await add_book(postgres, 0)
    household = HouseholdReadingSessionUseCases(postgres)
    # Not on the day after another one, so both have the same days around them.
    for number, count in ((100, 1), (102, 3)):
        await read_on_a_day(postgres, book, number)
        await name_words(postgres, number, count)

    async def queries(number: int, words: int) -> int:
        session = ReadingSessionId(UUID(int=3000 + number))
        read = partial(household.of_reader, parent, ACCOUNT.id, session)
        statements = await statements_of(read)
        assert all(each.startswith("SELECT") for each in statements)
        assert not any(" FOR UPDATE" in each or " FOR SHARE" in each for each in statements)
        found = await read()
        assert not isinstance(found, Rejected)
        assert len(found.words or ()) == words
        return len(statements)

    # Each earlier reading session tells a reading speed (SPEED-001).
    for number in range(3):
        await read_on_a_day(postgres, book, number)
    few = await queries(100, 1)
    assert await queries(102, 3) == few

    for number in range(3, 30):
        await read_on_a_day(postgres, book, number)

    assert await queries(100, 1) == few
    assert await queries(102, 3) == few


@pytest.mark.requirement("ACC-012", "STAT-013", "STAT-014")
async def test_what_a_parent_is_told_only_reads_and_takes_as_many_queries_for_more_reading(
    postgres: PostgresDatabase,
) -> None:
    parent = Account(id=AccountId(UUID(int=9001)), name=AccountName("Parent"), role="parent")
    async with postgres.begin() as work:
        assert await work.accounts.add(ACCOUNT, PasswordHash("a hash"))
        assert await work.accounts.add(parent, PasswordHash("a hash"))
    finished = await add_book(postgres, 0)
    await read_on_a_day(postgres, finished, 100)
    async with postgres.begin() as work:
        await work.pages.finish(FinishedBook(ACCOUNT.id, finished, NOW + timedelta(days=101)))
    book = await add_book(postgres, 1)
    household = HouseholdReadingUseCases(postgres)
    reads = (
        partial(household.overview, parent, ACCOUNT.id),
        partial(household.statistics, parent, ACCOUNT.id),
    )

    async def queries(numbers: range) -> list[int]:
        for number in numbers:
            await read_on_a_day(postgres, book, number)
            await read_with_pauses(postgres, book, number)
        taken: list[int] = []
        for read in reads:
            statements = await statements_of(read)
            assert all(each.startswith("SELECT") for each in statements)
            assert not any("FOR UPDATE" in each for each in statements)
            taken.append(len(statements))
        return taken

    few = await queries(range(3))

    assert await queries(range(3, 30)) == few
