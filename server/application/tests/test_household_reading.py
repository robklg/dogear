"""What a parent is told of the reading of a reader."""

from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Literal
from uuid import UUID

import pytest

from dogear_adapters.fakes import MemoryDatabase, ScriptedPageReader
from dogear_application.assessment import AssessmentUseCases
from dogear_application.books import BookUseCases
from dogear_application.ports import PasswordHash, ReadPages
from dogear_application.reading import ReadingSessionView, ReadingUseCases
from dogear_application.rewards import RewardUseCases
from dogear_application.statistics import (
    BookReadLast,
    HouseholdReadingUseCases,
    ReadingOverTime,
    ReadingOverview,
    StatisticsUseCases,
)
from dogear_derived.statistics import DayRead
from dogear_derived.streak import Streak
from dogear_domain.accounts import Account, AccountName, BirthDate, Role
from dogear_domain.books import Book
from dogear_domain.identifiers import AccountId, BookId, ReadingSessionId, ScanId
from dogear_domain.reading import ReadPage
from dogear_domain.rejection import Rejected
from dogear_domain.skills import Skill

READER = AccountId(UUID(int=101))
OTHER_READER = AccountId(UUID(int=102))
PARENT = AccountId(UUID(int=103))
OTHER_PARENT = AccountId(UUID(int=104))
UNKNOWN = AccountId(UUID(int=199))
START = datetime(2026, 3, 1, 16, 0, tzinfo=UTC)
PHOTO = b"\xff\xd8\xff\xe0 a page"

type Operation = Literal["overview", "statistics"]
OPERATIONS: tuple[Operation, ...] = ("overview", "statistics")


def account(number: AccountId, role: Role = "reader") -> Account:
    return Account(id=number, name=AccountName(f"Account {number.int}"), role=role)


@dataclass(frozen=True, slots=True)
class Family:
    """Two readers and two parents, and what they do."""

    database: MemoryDatabase
    books: BookUseCases
    reading: ReadingUseCases

    @property
    def household(self) -> HouseholdReadingUseCases:
        return HouseholdReadingUseCases(database=self.database)

    @property
    def statistics(self) -> StatisticsUseCases:
        return StatisticsUseCases(database=self.database)

    async def stored(self, number: AccountId) -> Account:
        async with self.database.begin() as work:
            found = await work.accounts.account(number)
        assert found is not None
        return found

    async def overview(self) -> ReadingOverview:
        """What the parent is told of the reader."""
        found = await self.household.overview(await self.stored(PARENT), READER)
        assert isinstance(found, ReadingOverview)
        return found

    async def over_time(self) -> ReadingOverTime:
        found = await self.household.statistics(await self.stored(PARENT), READER)
        assert isinstance(found, ReadingOverTime)
        return found

    async def book_read_last(self) -> BookReadLast:
        found = (await self.overview()).book_read_last
        assert found is not None
        return found

    async def asked(
        self, operation: Operation, principal: AccountId, about: AccountId
    ) -> ReadingOverview | ReadingOverTime | Rejected[str]:
        by = await self.stored(principal)
        if operation == "overview":
            return await self.household.overview(by, about)
        return await self.household.statistics(by, about)

    async def add_book(self, adder: AccountId = READER, title: str = "The Crow") -> Book:
        book = await self.books.add(adder, title, "en", 148)
        assert isinstance(book, Book)
        return book


@pytest.fixture
async def family(
    with_readers: MemoryDatabase, books: BookUseCases, reading: ReadingUseCases
) -> Family:
    async with with_readers.begin() as work:
        for number in (PARENT, OTHER_PARENT):
            _ = await work.accounts.add(account(number, "parent"), PasswordHash("a hash"))
    return Family(with_readers, books, reading)


@pytest.fixture
async def book(family: Family) -> Book:
    found = await family.add_book(title="The Fox and the Crow")
    family.database.link(found.id, OTHER_READER)
    family.database.link(found.id, PARENT)
    return found


def session_id(nth: int) -> ReadingSessionId:
    return ReadingSessionId(UUID(int=200 + nth))


def start_of(day: int) -> datetime:
    return START + timedelta(days=day)


async def photograph(
    reading: ReadingUseCases,
    nth: int,
    *numbers: int | None,
    reader: AccountId = READER,
    words: int = 1500,
) -> None:
    """A photo of each of these pages in reading session `nth`.

    A page holds words enough that a timer of 20 minutes did not run far longer.
    """
    page_reader = reading.page_reader
    assert isinstance(page_reader, ScriptedPageReader)
    for index, number in enumerate(numbers):
        content = " ".join([("ox", "ax", "ex")[index]] * words)
        page = ReadPage(number=number, text=content, framing="whole", legibility="clear")
        page_reader.answer = ReadPages(pages=[page], model="a-model")
        scan = ScanId(UUID(int=1000 * nth + index))
        _ = await reading.scan(reader, session_id(nth), scan, PHOTO, start_of(1))


async def hand_in(
    reading: ReadingUseCases, nth: int, at: datetime, reader: AccountId = READER
) -> None:
    _ = await reading.complete_without_summary(reader, session_id(nth), at)
    # Until the device tells that the pages are complete, the score counts no time.
    assert await reading.pages_complete(reader, session_id(nth), "en") is None


async def record(
    reading: ReadingUseCases,
    book: Book,
    nth: int,
    *numbers: int | None,
    day: int | None = None,
    reader: AccountId = READER,
) -> datetime:
    """Reading session `nth` of 20 minutes, not handed in, with a photo of each of these pages."""
    at = start_of(nth if day is None else day)
    _ = await reading.start(reader, session_id(nth), book.id, at)
    _ = await reading.stop(reader, session_id(nth), at + timedelta(minutes=20))
    await photograph(reading, nth, *numbers, reader=reader)
    return at


async def read(
    reading: ReadingUseCases,
    book: Book,
    nth: int,
    *numbers: int | None,
    day: int | None = None,
    reader: AccountId = READER,
) -> None:
    """As `record`, and handed in."""
    at = await record(reading, book, nth, *numbers, day=day, reader=reader)
    await hand_in(reading, nth, at + timedelta(hours=1), reader)


@pytest.mark.requirement("ACC-012")
@pytest.mark.parametrize("operation", OPERATIONS)
@pytest.mark.parametrize("about", [OTHER_READER, UNKNOWN, READER])
async def test_a_reader_is_told_nothing_of_anybody(
    family: Family, operation: Operation, about: AccountId
) -> None:
    assert await family.asked(operation, READER, about) == Rejected("not_a_parent")


@pytest.mark.requirement("ACC-012")
@pytest.mark.parametrize("operation", OPERATIONS)
async def test_a_parent_who_asks_about_an_unknown_account_is_told_so(
    family: Family, operation: Operation
) -> None:
    assert await family.asked(operation, PARENT, UNKNOWN) == Rejected("account_not_found")


@pytest.mark.requirement("ACC-012")
@pytest.mark.parametrize("operation", OPERATIONS)
@pytest.mark.parametrize("about", [OTHER_PARENT, PARENT])
async def test_what_a_parent_reads_is_told_to_no_parent(
    family: Family, operation: Operation, about: AccountId
) -> None:
    own = await family.add_book(about)
    await read(family.reading, own, 1, 11, reader=about)

    assert await family.asked(operation, PARENT, about) == Rejected("account_not_a_reader")


@pytest.mark.requirement("ACC-012", "STAT-013")
async def test_the_overview_holds_the_facts_of_the_reader_only(family: Family, book: Book) -> None:
    await read(family.reading, book, 1, 11)
    await read(family.reading, book, 2, 40, reader=OTHER_READER)
    await read(family.reading, book, 3, 50, reader=PARENT)

    assert await family.overview() == ReadingOverview(
        days=[DayRead(date(2026, 3, 2), 20)],
        streak=Streak(1, date(2026, 3, 2)),
        book_read_last=BookReadLast(book, last_page=11, finished=False),
    )


@pytest.mark.requirement("ACC-012", "STAT-014")
async def test_the_statistics_hold_the_facts_of_the_reader_only(family: Family, book: Book) -> None:
    await read(family.reading, book, 1, 11)
    await read(family.reading, book, 2, 40, reader=OTHER_READER)
    await read(family.reading, book, 3, 50, reader=PARENT)

    found = await family.over_time()

    assert [each.day for each in found.sessions] == [date(2026, 3, 2)]
    assert found.sessions == await family.statistics.over_time(await family.stored(READER))


@pytest.mark.requirement("STAT-013")
async def test_a_reader_without_a_reading_session_has_an_empty_overview(family: Family) -> None:
    assert await family.overview() == ReadingOverview([], None, None)


@pytest.mark.requirement("STAT-013")
async def test_the_days_and_the_streak_are_those_of_the_reader(family: Family, book: Book) -> None:
    for nth in (1, 2, 4, 5, 6):
        await read(family.reading, book, nth)

    found = await family.overview()

    reader = await family.stored(READER)
    assert found.days == await family.statistics.days_over_time(reader)
    assert found.streak == (await RewardUseCases(family.database).standing(reader)).streak
    # The days are long past: the streak is told with its last day.
    assert found.streak == Streak(3, date(2026, 3, 7))


@pytest.mark.requirement("STAT-013")
async def test_an_unfinished_reading_session_counts_for_its_day_and_gives_the_book(
    family: Family, book: Book
) -> None:
    _ = await record(family.reading, book, 1)

    found = await family.overview()

    assert found.days == [DayRead(date(2026, 3, 2), 20)]
    assert found.book_read_last == BookReadLast(book, last_page=None, finished=False)


@pytest.mark.requirement("STAT-013")
async def test_a_reading_session_whose_timer_runs_gives_the_book_and_no_day(
    family: Family, book: Book
) -> None:
    _ = await family.reading.start(READER, session_id(1), book.id, start_of(1))

    found = await family.overview()

    assert found.days == []
    assert found.book_read_last == BookReadLast(book, last_page=None, finished=False)


@pytest.mark.requirement("STAT-013")
async def test_the_reading_session_that_started_last_decides_the_book(
    family: Family, book: Book
) -> None:
    newer = await family.add_book()
    _ = await record(family.reading, book, 1)
    await read(family.reading, newer, 2)
    # The older one is handed in afterwards.
    await hand_in(family.reading, 1, start_of(3))

    assert (await family.book_read_last()).book == newer


@pytest.mark.requirement("STAT-013")
async def test_of_two_that_started_at_once_the_higher_identifier_decides(
    family: Family, book: Book
) -> None:
    other = await family.add_book()
    await read(family.reading, other, 2, day=1)
    await read(family.reading, book, 1, day=1)

    assert (await family.book_read_last()).book == other


@pytest.mark.requirement("STAT-013")
async def test_the_page_is_the_highest_of_the_last_handed_in_reading_session_in_the_book(
    family: Family, book: Book
) -> None:
    await read(family.reading, book, 1, 30, 31)
    await read(family.reading, book, 2, 12, 13)

    assert (await family.book_read_last()).last_page == 13

    _ = await record(family.reading, book, 3, 40)

    assert (await family.book_read_last()).last_page == 13


@pytest.mark.requirement("STAT-013")
@pytest.mark.parametrize("numbers", [(), (None,)])
async def test_a_book_without_a_numbered_page_has_no_page(
    family: Family, book: Book, numbers: tuple[int | None, ...]
) -> None:
    await read(family.reading, book, 1, *numbers)

    assert (await family.book_read_last()).last_page is None


@pytest.mark.requirement("STAT-013")
async def test_a_book_without_a_handed_in_reading_session_has_no_page(
    family: Family, book: Book
) -> None:
    _ = await record(family.reading, book, 1, 12)

    assert (await family.book_read_last()).last_page is None


@pytest.mark.requirement("STAT-013")
async def test_a_finished_book_stays_finished_until_it_is_handed_in_again(
    family: Family, book: Book
) -> None:
    await read(family.reading, book, 1, 12)
    assert await family.reading.finish_book(READER, book.id, start_of(2)) is None

    assert await family.book_read_last() == BookReadLast(book, None, finished=True)

    _ = await record(family.reading, book, 3, 20)

    assert await family.book_read_last() == BookReadLast(book, None, finished=True)

    await hand_in(family.reading, 3, start_of(4))

    assert await family.book_read_last() == BookReadLast(book, 20, finished=False)


@pytest.mark.requirement("STAT-013")
async def test_after_the_deletion_of_the_book_the_one_before_it_is_read_last(
    family: Family, book: Book
) -> None:
    newer = await family.add_book()
    await read(family.reading, book, 1)
    await read(family.reading, newer, 2)

    assert await family.books.delete(await family.stored(READER), newer.id) is None

    assert (await family.book_read_last()).book == book


async def understood(
    reading: ReadingUseCases, assessment: AssessmentUseCases, book: Book, nth: int
) -> None:
    """A reading session of 600 words in 20 minutes, with every question answered right."""
    at = start_of(nth)
    goals: tuple[Skill, ...] = ("comprehension",)
    _ = await reading.start(READER, session_id(nth), book.id, at, goals)
    _ = await reading.stop(READER, session_id(nth), at + timedelta(minutes=20))
    await photograph(reading, nth, 12, words=600)
    await hand_in(reading, nth, at + timedelta(hours=1))
    while await assessment.assess_next() is not None:
        pass
    found = await reading.get(READER, session_id(nth))
    assert isinstance(found, ReadingSessionView)
    assert found.quiz is not None
    for state in found.quiz.questions:
        question = state.question
        answered = await reading.answer(READER, session_id(nth), question.id, question.right)
        assert not isinstance(answered, Rejected)


@pytest.mark.requirement("STAT-014")
async def test_the_statistics_are_those_that_the_reader_gets_by_their_own_birth_date(
    family: Family, assessment: AssessmentUseCases, book: Book
) -> None:
    async with family.database.begin() as work:
        await work.accounts.set_tier(READER, BirthDate(date(2019, 1, 1)), None)
    await understood(family.reading, assessment, book, 1)

    found = await family.over_time()

    assert found.sessions == await family.statistics.over_time(await family.stored(READER))
    (session,) = found.sessions
    values = {each.key: each.value for each in session.statistics}
    # At the usual speed of an account without a birth date the timer ran far longer.
    assert (values["reading_minutes"], values["reading_speed"]) == (20, 30)


@pytest.mark.requirement("STAT-014")
async def test_each_book_of_a_handed_in_reading_session_is_titled_once(
    family: Family, book: Book
) -> None:
    deleted = await family.add_book(title="The Owl")
    unfinished = await family.add_book()
    await read(family.reading, book, 1)
    await read(family.reading, book, 2)
    await read(family.reading, deleted, 3)
    _ = await record(family.reading, unfinished, 4)
    assert await family.books.delete(await family.stored(READER), deleted.id) is None

    found = await family.over_time()

    assert [each.book for each in found.sessions] == [book.id, book.id]
    assert found.titles == {BookId(book.id): "The Fox and the Crow"}


@pytest.mark.requirement("STAT-014")
async def test_a_reader_without_a_reading_session_has_nothing_over_time(family: Family) -> None:
    found = await family.over_time()

    assert (list(found.sessions), dict(found.titles)) == ([], {})


@pytest.mark.requirement("ACC-012")
async def test_what_a_reader_is_answered_stays_after_a_parent_asked(
    family: Family, book: Book
) -> None:
    await read(family.reading, book, 1, 11)
    reader = await family.stored(READER)

    async def answered() -> tuple[object, ...]:
        return (
            await family.statistics.over_time(reader),
            await family.statistics.days_over_time(reader),
            await RewardUseCases(family.database).standing(reader),
            await family.books.list_all(reader),
        )

    before = await answered()
    _ = await family.overview()
    _ = await family.over_time()

    assert await answered() == before


@pytest.mark.requirement("BOOK-016", "ACC-012")
async def test_the_books_of_a_reader_stay_out_of_the_list_of_a_parent_who_asked(
    family: Family,
) -> None:
    own = await family.add_book()
    await read(family.reading, own, 1)

    _ = await family.overview()
    _ = await family.over_time()

    assert await family.books.list_all(await family.stored(PARENT)) == []
