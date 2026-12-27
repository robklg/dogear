"""The themes of an account: what it owns, what it buys and what it chooses, on the fakes."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from uuid import UUID

import pytest

from dogear_adapters.fakes import (
    FixedClock,
    MemoryDatabase,
    ScriptedPageReader,
    SequentialIdentifiers,
)
from dogear_application.accounts import AccountUseCases
from dogear_application.assessment import AssessmentUseCases
from dogear_application.books import BookUseCases
from dogear_application.challenges import ChallengeUseCases
from dogear_application.ports import PasswordHash, ReadPages
from dogear_application.reading import ReadingSessionView, ReadingUseCases
from dogear_application.rewards import (
    ConditionView,
    OfferedTheme,
    RewardUseCases,
    ThemesView,
    ThemeUseCases,
)
from dogear_application.statistics import StatisticsUseCases
from dogear_derived.challenges import may_be_due
from dogear_domain.accounts import (
    FREE_THEMES,
    Account,
    AccountName,
    Role,
    Theme,
    ThemePurchase,
)
from dogear_domain.assessment import Question
from dogear_domain.books import Book
from dogear_domain.challenges import ChallengeAnswer, ChallengeOffer
from dogear_domain.identifiers import (
    AccountId,
    BookId,
    ChallengeId,
    QuestionId,
    ReadingSessionId,
    ScanId,
)
from dogear_domain.reading import ReadPage
from dogear_domain.rejection import Rejected

READER = AccountId(UUID(int=101))
OTHER_READER = AccountId(UUID(int=102))
PARENT = AccountId(UUID(int=103))
PHOTO = b"\xff\xd8\xff\xe0 a page"
FIRST_DAY = date(2026, 1, 1)
STORY = "The crow held a morsel of cheese on its perch and the fox saw its beak."


def moment(number: int, hour: int = 12) -> datetime:
    return datetime(2026, 1, 1, hour, tzinfo=UTC) + timedelta(days=number)


@dataclass(frozen=True, slots=True)
class App:
    books: BookUseCases
    reading: ReadingUseCases
    assessment: AssessmentUseCases
    database: MemoryDatabase
    page_reader: ScriptedPageReader
    themes: ThemeUseCases
    rewards: RewardUseCases

    async def account(self, account: AccountId = READER) -> Account:
        async with self.database.begin() as work:
            found = await work.accounts.account(account)
        assert found is not None
        return found

    async def add_account(self, number: int, role: Role) -> AccountId:
        account = Account(AccountId(UUID(int=number)), AccountName(f"Account {number}"), role)
        async with self.database.begin() as work:
            assert await work.accounts.add(account, PasswordHash("a hash"))
        return account.id

    async def add_book(self, account: AccountId = READER) -> BookId:
        book = await self.books.add(account, "The Fox and the Crow", "en", 48)
        assert isinstance(book, Book)
        return book.id

    async def read(
        self, book: BookId, on: int, reader: AccountId = READER, minutes: int = 30
    ) -> ReadingSessionId:
        session = ReadingSessionId(UUID(int=1000 + on + reader.int * 100_000))
        start = moment(on, 9)
        _ = await self.reading.start(reader, session, book, start)
        stop = start + timedelta(minutes=minutes)
        _ = await self.reading.stop(reader, session, stop)
        _ = await self.reading.complete_without_summary(reader, session, stop)
        assert await self.reading.pages_complete(reader, session, "en") is None
        return session

    async def read_days(
        self, book: BookId, days: Sequence[int], reader: AccountId = READER
    ) -> None:
        for on in days:
            _ = await self.read(book, on, reader)

    async def earn(self, reader: AccountId = READER) -> BookId:
        """Eleven days in a row of 30 minutes: 710 points, above the price of the first theme."""
        book = await self.add_book(reader)
        await self.read_days(book, range(11), reader)
        return book

    async def finish(self, count: int) -> list[BookId]:
        found = [await self.add_book() for _ in range(count)]
        for number, book in enumerate(found):
            assert await self.reading.finish_book(READER, book, moment(number)) is None
        return found

    async def record(self, theme: Theme, price: int, account: AccountId = READER) -> None:
        """A purchase that was stored at a price of its own."""
        async with self.database.begin() as work:
            await work.purchases.add(ThemePurchase(account, theme, price, moment(20)))

    async def met_challenges(self, count: int) -> None:
        """Checks of words that the reader accepted and answered right."""
        for number in range(count):
            day = FIRST_DAY + timedelta(days=number)
            offer = ChallengeOffer(
                ChallengeId(UUID(int=500 + number)),
                READER,
                "earlier_words",
                moment(number),
                day,
                target=1,
            )
            question = Question(
                QuestionId(UUID(int=600 + number)), "What?", ("a", "b", "c"), 0, "A fox.", 1, "word"
            )
            async with self.database.begin() as work:
                assert await work.challenges.add(offer, (question,))
                accepted = ChallengeAnswer("accepted", moment(number), day)
                await work.challenges.add_answer(offer.id, accepted)
        challenges = ChallengeUseCases(self.database, self.themes.clock, SequentialIdentifiers(900))
        for number in range(count):
            _ = await challenges.answer_question(
                await self.account(),
                ChallengeId(UUID(int=500 + number)),
                QuestionId(UUID(int=600 + number)),
                0,
            )

    async def of_account(self, account: AccountId = READER) -> ThemesView:
        return await self.themes.of_account(await self.account(account))

    async def owned(self, account: AccountId = READER) -> list[Theme]:
        return [each.theme for each in (await self.of_account(account)).themes if each.owned]

    async def entry(self, theme: Theme) -> OfferedTheme:
        return next(each for each in (await self.of_account()).themes if each.theme == theme)

    async def buy(
        self, theme: Theme, price: int, account: AccountId = READER
    ) -> ThemesView | Rejected[str]:
        return await self.themes.buy(await self.account(account), theme, price)

    async def choose(
        self, theme: Theme | None, account: AccountId = READER
    ) -> Account | Rejected[str]:
        return await self.themes.choose(await self.account(account), theme)

    async def balance(self, account: AccountId = READER) -> int:
        return await self.rewards.balance(await self.account(account))


@pytest.fixture
def use_cases(
    books: BookUseCases, reading: ReadingUseCases, assessment: AssessmentUseCases
) -> tuple[BookUseCases, ReadingUseCases, AssessmentUseCases]:
    return books, reading, assessment


@pytest.fixture
def app(
    use_cases: tuple[BookUseCases, ReadingUseCases, AssessmentUseCases],
    database: MemoryDatabase,
    page_reader: ScriptedPageReader,
    clock: FixedClock,
) -> App:
    themes = ThemeUseCases(database, clock)
    return App(*use_cases, database, page_reader, themes, RewardUseCases(database))


@pytest.mark.requirement("THEME-005")
async def test_a_new_account_has_no_points_and_owns_no_further_theme(app: App) -> None:
    found = await app.of_account()

    assert found == ThemesView(
        0,
        (
            OfferedTheme("meadow", owned=False, price=700),
            OfferedTheme("deep_sea", owned=False, price=1400),
            OfferedTheme("strawberry", owned=False, price=2100),
            OfferedTheme("campfire", owned=False, condition=ConditionView("streak_days", 30, 0)),
            OfferedTheme(
                "treasure_map", owned=False, condition=ConditionView("finished_books", 5, 0)
            ),
            OfferedTheme(
                "northern_lights", owned=False, condition=ConditionView("met_challenges", 5, 0)
            ),
        ),
    )


@pytest.mark.requirement("THEME-005")
async def test_how_far_an_account_is_counts_up_with_its_reading(app: App) -> None:
    book = await app.add_book()
    await app.read_days(book, [0, 1, 2])
    _ = await app.finish(2)
    await app.met_challenges(1)

    found = await app.of_account()

    reached = [each.condition.reached for each in found.themes if each.condition is not None]
    assert reached == [3, 2, 1]
    assert found.points == await app.balance() > 0


@pytest.mark.requirement("THEME-005")
async def test_an_account_gets_nothing_of_another_account(app: App) -> None:
    _ = await app.earn()
    _ = await app.finish(5)
    assert isinstance(await app.buy("meadow", 700), ThemesView)

    other = await app.of_account(OTHER_READER)

    assert other.points == 0
    assert not any(each.owned for each in other.themes)
    assert [each.condition.reached for each in other.themes if each.condition] == [0, 0, 0]


@pytest.mark.requirement("THEME-001", "SCORE-005")
async def test_a_purchase_lowers_the_balance_by_the_price(app: App) -> None:
    _ = await app.earn()
    before = await app.balance()

    bought = await app.buy("meadow", 700)

    assert isinstance(bought, ThemesView)
    assert (before, bought.points, await app.balance()) == (710, 10, 10)
    assert bought == await app.of_account()
    assert await app.owned() == ["meadow"]
    async with app.database.begin() as work:
        stored = await work.purchases.of_account(READER)
    assert stored == [ThemePurchase(READER, "meadow", 700, app.themes.clock.now())]


@pytest.mark.requirement("THEME-001", "SCORE-005")
async def test_the_price_that_was_paid_counts_whatever_the_theme_costs_now(app: App) -> None:
    _ = await app.earn()
    await app.record("meadow", 500)

    assert await app.balance() == 210
    assert (await app.of_account()).points == 210


@pytest.mark.requirement("SCORE-005")
async def test_an_account_without_a_day_that_bought_has_a_balance_of_zero(app: App) -> None:
    await app.record("meadow", 700)

    assert await app.balance() == 0
    assert await app.owned() == ["meadow"]


@pytest.mark.requirement("THEME-006")
@pytest.mark.parametrize(
    ("theme", "price", "refusal"),
    [
        ("meadow", 600, "theme_not_for_sale"),
        ("campfire", 700, "theme_not_for_sale"),
        ("deep_sea", 1400, "balance_too_low"),
        ("dark", 700, "theme_owned"),
    ],
)
async def test_a_refused_purchase_records_nothing(
    app: App, theme: Theme, price: int, refusal: str
) -> None:
    _ = await app.earn()

    assert await app.buy(theme, price) == Rejected(refusal)

    assert await app.balance() == 710
    async with app.database.begin() as work:
        assert await work.purchases.of_account(READER) == []


@pytest.mark.requirement("THEME-001", "THEME-006")
async def test_a_repeated_purchase_is_recorded_once(app: App) -> None:
    _ = await app.earn()
    assert isinstance(await app.buy("meadow", 700), ThemesView)

    assert await app.buy("meadow", 700) == Rejected("theme_owned")

    async with app.database.begin() as work:
        assert len(await work.purchases.of_account(READER)) == 1
    assert await app.balance() == 10


@pytest.mark.requirement("THEME-002", "SCORE-005")
async def test_a_deleted_book_after_a_purchase_leaves_the_theme_and_a_balance_of_zero(
    app: App,
) -> None:
    book = await app.add_book()
    await app.read_days(book, range(10))
    little = await app.add_book()
    _ = await app.read(little, 10)
    assert isinstance(await app.buy("meadow", 700), ThemesView)

    assert await app.books.delete(await app.account(), little) is None

    assert await app.balance() == 0
    assert await app.owned() == ["meadow"]


@pytest.mark.requirement("THEME-007")
@pytest.mark.parametrize("theme", [None, *FREE_THEMES])
async def test_every_account_chooses_light_dark_and_no_theme(app: App, theme: Theme | None) -> None:
    chosen = await app.choose(theme)

    assert isinstance(chosen, Account)
    assert chosen.theme == theme
    assert await app.account() == chosen


@pytest.mark.requirement("THEME-007")
async def test_a_bought_and_an_earned_theme_are_chosen(app: App) -> None:
    _ = await app.earn()
    assert isinstance(await app.buy("meadow", 700), ThemesView)
    _ = await app.finish(5)

    bought = await app.choose("meadow")
    assert isinstance(bought, Account)
    assert (bought.theme, (await app.account()).theme) == ("meadow", "meadow")
    earned = await app.choose("treasure_map")
    assert isinstance(earned, Account)
    assert (await app.account()).theme == "treasure_map"


@pytest.mark.requirement("THEME-007")
@pytest.mark.parametrize("theme", ["meadow", "campfire", "treasure_map", "northern_lights"])
async def test_a_theme_that_is_not_owned_is_refused_and_the_earlier_one_stays(
    app: App, theme: Theme
) -> None:
    _ = await app.choose("dark")

    assert await app.choose(theme) == Rejected("theme_not_owned")

    assert (await app.account()).theme == "dark"


@pytest.mark.requirement("THEME-007", "THEME-002")
async def test_a_chosen_earned_theme_stays_after_its_fifth_book_was_deleted(app: App) -> None:
    books = await app.finish(5)
    assert isinstance(await app.choose("treasure_map"), Account)

    assert await app.books.delete(await app.account(), books[0]) is None

    assert await app.owned() == []
    assert (await app.account()).theme == "treasure_map"


@pytest.mark.requirement("THEME-003")
async def test_a_book_that_is_read_on_after_its_finish_still_counts(app: App) -> None:
    books = await app.finish(5)

    _ = await app.read(books[0], 30)

    assert await app.owned() == ["treasure_map"]


@pytest.mark.requirement("THEME-003", "THEME-007")
async def test_a_theme_of_a_streak_that_broke_is_chosen_again(app: App) -> None:
    book = await app.add_book()
    await app.read_days(book, range(30))
    assert isinstance(await app.choose("campfire"), Account)
    _ = await app.choose("dark")
    _ = await app.read(book, 40)

    again = await app.choose("campfire")

    assert isinstance(again, Account)
    assert again.theme == "campfire"
    assert (await app.entry("campfire")).condition == ConditionView("streak_days", 30, 30)


@pytest.mark.requirement("THEME-003")
async def test_five_met_challenges_earn_the_northern_lights(app: App) -> None:
    await app.met_challenges(4)
    assert await app.owned() == []

    async with app.database.begin() as work:
        day = FIRST_DAY + timedelta(days=9)
        offer = ChallengeOffer(
            ChallengeId(UUID(int=504)), READER, "earlier_words", moment(9), day, target=1
        )
        question = Question(
            QuestionId(UUID(int=604)), "What?", ("a", "b", "c"), 0, "A fox.", 1, "word"
        )
        assert await work.challenges.add(offer, (question,))
        await work.challenges.add_answer(offer.id, ChallengeAnswer("accepted", moment(9), day))
    challenges = ChallengeUseCases(app.database, app.themes.clock, SequentialIdentifiers(900))
    _ = await challenges.answer_question(await app.account(), offer.id, question.id, 0)

    assert await app.owned() == ["northern_lights"]


@pytest.mark.requirement("ACC-010", "ACC-011", "THEME-007")
async def test_a_reader_and_a_parent_each_set_their_own_goals_and_theme(
    accounts: AccountUseCases, database: MemoryDatabase, clock: FixedClock
) -> None:
    themes = ThemeUseCases(database, clock)
    parent = await accounts.create("Parent", "parent", "open sesame")
    reader = await accounts.create("Reader", "reader", "open sesame")
    other = await accounts.create("Other", "reader", "open sesame")
    assert isinstance(parent, Account)
    assert isinstance(reader, Account)
    assert isinstance(other, Account)

    chosen = await accounts.set_goals(reader, ["reading_speed", "vocabulary", "vocabulary"])
    assert isinstance(chosen, Account)
    themed = await themes.choose(chosen, "dark")
    of_the_parent = await accounts.set_goals(parent, ["comprehension"])
    assert isinstance(of_the_parent, Account)
    themed_parent = await themes.choose(of_the_parent, "light")

    assert isinstance(themed, Account)
    household = await accounts.household(parent)
    assert isinstance(household, tuple)
    assert (themed.goals, themed.theme) == (("vocabulary", "reading_speed"), "dark")
    stored = {account.name: account for account in household}
    assert stored == {"Reader": themed, "Parent": themed_parent, "Other": other}


@pytest.mark.requirement("ACC-011", "THEME-007")
async def test_a_theme_that_is_cleared_leaves_the_choice_to_the_device(app: App) -> None:
    dark = await app.choose("dark")
    assert isinstance(dark, Account)

    cleared = await app.themes.choose(dark, None)

    assert isinstance(cleared, Account)
    assert cleared.theme is None
    assert await app.account() == cleared


@pytest.mark.requirement("THEME-006")
async def test_a_parent_who_reads_buys_and_chooses(app: App) -> None:
    parent = await app.add_account(PARENT.int, "parent")
    _ = await app.earn(parent)

    assert isinstance(await app.buy("meadow", 700, parent), ThemesView)
    chosen = await app.choose("meadow", parent)

    assert isinstance(chosen, Account)
    assert chosen.theme == "meadow"


@dataclass(frozen=True, slots=True)
class Told:
    """What a reader is asked and what is measured of them."""

    questions: Sequence[tuple[str, list[str], str]]
    score: object
    streak: object
    statistics: Sequence[object]
    challenge: tuple[object, ...]


async def told(app: App, challenges: ChallengeUseCases, reader: AccountId, on: int) -> Told:
    book = await app.add_book(reader)
    session = ReadingSessionId(UUID(int=7000 + reader.int))
    start = moment(on - 1, 9)
    stop = start + timedelta(minutes=20)
    _ = await app.reading.start(reader, session, book, start, goals=("comprehension",))
    _ = await app.reading.stop(reader, session, stop)
    page = ReadPage(number=12, text=f"{STORY} " + "so " * 200, framing="whole", legibility="clear")
    app.page_reader.answer = ReadPages(pages=[page], model="a-model")
    scan = ScanId(UUID(int=8000 + reader.int))
    _ = await app.reading.scan(reader, session, scan, PHOTO, stop)
    _ = await app.reading.complete_without_summary(reader, session, stop)
    assert await app.reading.pages_complete(reader, session, "en") is None
    _ = await app.assessment.assess_next()
    view = await app.reading.get(reader, session)
    assert isinstance(view, ReadingSessionView)
    assert view.quiz is not None
    account = await app.account(reader)
    standing = await app.rewards.standing(account)
    over_time = await StatisticsUseCases(app.database).over_time(account)
    day = FIRST_DAY + timedelta(days=on)
    offered = await challenges.of_day(account, day)
    assert offered is not None
    return Told(
        # The place of the right option is drawn anew for each assessment.
        questions=[
            (each.question.text, sorted(each.question.options), each.question.kind)
            for each in view.quiz.questions
        ],
        score=view.quiz.score,
        streak=standing.streak,
        statistics=[(each.day, each.statistics) for each in over_time],
        challenge=(offered.offer.kind, offered.offer.target, offered.offer.usual),
    )


@pytest.mark.requirement("THEME-008")
async def test_a_bought_and_chosen_theme_changes_the_balance_and_nothing_else(app: App) -> None:
    for reader in (READER, OTHER_READER):
        _ = await app.earn(reader)
    assert isinstance(await app.buy("meadow", 700), ThemesView)
    assert isinstance(await app.choose("meadow"), Account)
    on = next(
        number
        for number in range(12, 400)
        if all(
            may_be_due(reader, FIRST_DAY + timedelta(days=number), None, ())
            for reader in (READER, OTHER_READER)
        )
    )
    clock = app.themes.clock
    assert isinstance(clock, FixedClock)
    clock.moment = moment(on)
    challenges = ChallengeUseCases(app.database, clock, SequentialIdentifiers(900))

    buyer = await told(app, challenges, READER, on)
    other = await told(app, challenges, OTHER_READER, on)

    assert buyer.questions
    assert buyer == other
    assert await app.balance(OTHER_READER) - await app.balance(READER) == 700
