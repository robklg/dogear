"""What a parent is told of the reading of a reader."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta, timezone
from typing import Literal
from uuid import UUID

import pytest

from dogear_adapters.fakes import MemoryDatabase, ScriptedPageReader
from dogear_application.assessment import AssessmentUseCases
from dogear_application.books import BookUseCases
from dogear_application.ports import PasswordHash, ReadPages
from dogear_application.reading import GivenWords, ReadingSessionView, ReadingUseCases
from dogear_application.rewards import RewardUseCases
from dogear_application.statistics import (
    BookOfReader,
    BookReadLast,
    HouseholdReadingUseCases,
    ReadingOverTime,
    ReadingOverview,
    ReadingSessionOfReader,
    ReadingSessionsPage,
    StatisticsUseCases,
)
from dogear_derived.statistics import DayRead, Statistic
from dogear_derived.streak import Streak
from dogear_domain.accounts import Account, AccountName, BirthDate, Role
from dogear_domain.books import Book
from dogear_domain.identifiers import AccountId, BookId, ReadingSessionId, ScanId
from dogear_domain.reading import GivenInterval, Reading, ReadPage
from dogear_domain.rejection import Rejected
from dogear_domain.skills import Skill

READER = AccountId(UUID(int=101))
OTHER_READER = AccountId(UUID(int=102))
PARENT = AccountId(UUID(int=103))
OTHER_PARENT = AccountId(UUID(int=104))
UNKNOWN = AccountId(UUID(int=199))
START = datetime(2026, 3, 1, 16, 0, tzinfo=UTC)
PHOTO = b"\xff\xd8\xff\xe0 a page"

type Operation = Literal["overview", "statistics", "reading_sessions", "books"]
OPERATIONS: tuple[Operation, ...] = ("overview", "statistics", "reading_sessions", "books")
type Told = (
    ReadingOverview | ReadingOverTime | ReadingSessionsPage | Sequence[BookOfReader] | Rejected[str]
)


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

    async def listed(self, page: int = 1, book: BookId | None = None) -> ReadingSessionsPage:
        parent = await self.stored(PARENT)
        found = await self.household.reading_sessions(parent, READER, page, book)
        assert isinstance(found, ReadingSessionsPage)
        return found

    async def session(self, nth: int) -> ReadingSessionOfReader:
        page = await self.listed()
        return next(each for each in page.reading_sessions if each.id == session_id(nth))

    async def statistics_of_session(self, nth: int) -> dict[str, int]:
        return values((await self.session(nth)).statistics)

    async def books_of_reader(self) -> Sequence[BookOfReader]:
        found = await self.household.books(await self.stored(PARENT), READER)
        assert not isinstance(found, Rejected)
        return found

    async def book_of_reader(self, book: BookId) -> BookOfReader:
        return next(each for each in await self.books_of_reader() if each.book.id == book)

    async def asked(self, operation: Operation, principal: AccountId, about: AccountId) -> Told:
        by = await self.stored(principal)
        if operation == "overview":
            return await self.household.overview(by, about)
        if operation == "statistics":
            return await self.household.statistics(by, about)
        if operation == "reading_sessions":
            return await self.household.reading_sessions(by, about)
        return await self.household.books(by, about)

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


def values(statistics: Sequence[Statistic]) -> dict[str, int]:
    return {each.key: each.value for each in statistics}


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
    _ = await family.listed()
    _ = await family.books_of_reader()

    assert await family.books.list_all(await family.stored(PARENT)) == []


async def started(
    reading: ReadingUseCases,
    book: Book,
    nth: int,
    goals: tuple[Skill, ...],
    *,
    words: int = 600,
) -> datetime:
    """Reading session `nth` of 20 minutes, not handed in, with these goals and no photo."""
    at = start_of(nth)
    _ = await reading.start(READER, session_id(nth), book.id, at, goals)
    _ = await reading.stop(READER, session_id(nth), at + timedelta(minutes=20))
    await photograph(reading, nth, 12, words=words)
    return at


@dataclass(frozen=True, slots=True)
class Looked:
    """What a reading session holds for the search for unknown words."""

    goals: tuple[Skill, ...] = ("vocabulary",)
    pages: tuple[int, ...] = (12,)


LOOKED = Looked()


async def worded(
    reading: ReadingUseCases, book: Book, nth: int, named: int | None, looked: Looked = LOOKED
) -> None:
    """A handed-in reading session whose hand-in names this many words, or tells of no search."""
    at = start_of(nth)
    _ = await reading.start(READER, session_id(nth), book.id, at, looked.goals)
    _ = await reading.stop(READER, session_id(nth), at + timedelta(minutes=20))
    await photograph(reading, nth, *looked.pages, words=600)
    given: GivenWords | None = (
        None if named is None else [(f"word{each}", "typed") for each in range(named)]
    )
    end = at + timedelta(hours=1)
    _ = await reading.complete_without_summary(READER, session_id(nth), end, given)
    assert await reading.pages_complete(READER, session_id(nth), "en") is None


@dataclass(frozen=True, slots=True)
class Assessing:
    """A reader's reading, and what assesses it."""

    reading: ReadingUseCases
    assessment: AssessmentUseCases
    book: Book

    async def assessed(self, nth: int, goals: tuple[Skill, ...] = ("comprehension",)) -> None:
        """A reading session of 1500 words with its questions, not answered.

        With so many words a timer of 20 minutes did not run far longer.
        """
        at = await started(self.reading, self.book, nth, goals, words=1500)
        given: GivenWords | None = [] if "vocabulary" in goals else None
        end = at + timedelta(hours=1)
        _ = await self.reading.complete_without_summary(READER, session_id(nth), end, given)
        assert await self.reading.pages_complete(READER, session_id(nth), "en") is None
        while await self.assessment.assess_next() is not None:
            pass

    async def answered(
        self, nth: int, goals: tuple[Skill, ...] = ("comprehension",), wrong: int = 0
    ) -> None:
        """As `assessed`, with every question answered, `wrong` basic ones wrong."""
        await self.assessed(nth, goals)
        await answer_all(self.reading, nth, wrong)


@pytest.fixture
def assessing(family: Family, assessment: AssessmentUseCases, book: Book) -> Assessing:
    return Assessing(family.reading, assessment, book)


async def answer_all(reading: ReadingUseCases, nth: int, wrong: int) -> None:
    found = await reading.get(READER, session_id(nth))
    assert isinstance(found, ReadingSessionView)
    assert found.quiz is not None
    left = wrong
    for state in found.quiz.questions:
        question = state.question
        is_wrong = question.kind == "basic" and left > 0
        left -= is_wrong
        option = (question.right + 1) % len(question.options) if is_wrong else question.right
        answer = await reading.answer(READER, session_id(nth), question.id, option)
        assert not isinstance(answer, Rejected)


@pytest.mark.requirement("STAT-015")
async def test_a_reader_without_a_reading_session_has_an_empty_page_of_them(
    family: Family,
) -> None:
    assert await family.listed() == ReadingSessionsPage((), more=False)


@pytest.mark.requirement("STAT-015")
async def test_the_reading_sessions_stand_by_their_starts_the_newest_first(
    family: Family, book: Book
) -> None:
    _ = await record(family.reading, book, 1)
    await read(family.reading, book, 2)
    _ = await record(family.reading, book, 3)
    # The oldest is handed in last.
    await hand_in(family.reading, 1, start_of(5))

    found = (await family.listed()).reading_sessions

    assert [(each.id, each.handed_in) for each in found] == [
        (session_id(3), False),
        (session_id(2), True),
        (session_id(1), True),
    ]
    newest = found[0]
    assert (newest.day, newest.started_at, newest.book) == (date(2026, 3, 4), start_of(3), book)


@pytest.mark.requirement("STAT-015")
async def test_of_two_listed_with_one_start_the_higher_identifier_stands_first(
    family: Family, book: Book
) -> None:
    _ = await record(family.reading, book, 5, day=1)
    await read(family.reading, book, 4, day=1)

    found = (await family.listed()).reading_sessions

    assert [each.id for each in found] == [session_id(5), session_id(4)]


@pytest.mark.requirement("STAT-015")
async def test_fifty_reading_sessions_are_one_page(family: Family, book: Book) -> None:
    for nth in range(50):
        _ = await record(family.reading, book, nth)

    found = await family.listed()

    assert (len(found.reading_sessions), found.more) == (50, False)

    _ = await record(family.reading, book, 50)
    first, second = await family.listed(), await family.listed(page=2)

    assert (len(first.reading_sessions), first.more) == (50, True)
    assert ([each.id for each in second.reading_sessions], second.more) == ([session_id(0)], False)
    assert await family.listed(page=3) == ReadingSessionsPage((), more=False)


@pytest.mark.requirement("STAT-015")
async def test_of_one_book_only_its_reading_sessions_are_listed_and_counted(
    family: Family, book: Book
) -> None:
    other = await family.add_book()
    anothers = await family.add_book(OTHER_READER)
    _ = await record(family.reading, other, 0)
    for nth in range(1, 51):
        _ = await record(family.reading, book, nth)

    found = await family.listed(book=book.id)

    assert (len(found.reading_sessions), found.more) == (50, False)
    assert [each.id for each in (await family.listed(book=other.id)).reading_sessions] == [
        session_id(0)
    ]
    for unknown in (anothers.id, BookId(UUID(int=999))):
        assert await family.listed(book=unknown) == ReadingSessionsPage((), more=False)


@pytest.mark.requirement("STAT-015", "ACC-012")
async def test_the_listed_reading_sessions_and_books_are_those_of_the_reader_only(
    family: Family, book: Book
) -> None:
    await read(family.reading, book, 1, 11)
    alone = (await family.listed(), await family.books_of_reader())
    await read(family.reading, book, 2, 40, reader=OTHER_READER)
    await read(family.reading, book, 3, 50, reader=PARENT)

    assert (await family.listed(), await family.books_of_reader()) == alone


@pytest.mark.requirement("STAT-015")
async def test_one_that_is_not_handed_in_has_the_time_of_its_ended_intervals_only(
    family: Family, book: Book
) -> None:
    at = await record(family.reading, book, 1, 12)
    resumed = at + timedelta(minutes=30)
    intervals = [
        GivenInterval(at, at + timedelta(minutes=20)),
        GivenInterval(resumed, resumed + timedelta(minutes=10)),
        GivenInterval(resumed + timedelta(hours=1), None),
    ]
    _ = await family.reading.record_timer(READER, session_id(1), intervals)

    assert await family.statistics_of_session(1) == {"reading_minutes": 30}


@pytest.mark.requirement("STAT-015")
async def test_one_whose_timer_runs_since_its_start_has_no_minutes(
    family: Family, book: Book
) -> None:
    _ = await family.reading.start(READER, session_id(1), book.id, start_of(1))

    assert await family.statistics_of_session(1) == {"reading_minutes": 0}


@pytest.mark.requirement("STAT-015")
async def test_the_time_of_a_handed_in_one_is_the_timer_until_it_is_told(
    family: Family, book: Book
) -> None:
    at = start_of(1)
    _ = await family.reading.start(READER, session_id(1), book.id, at)
    _ = await family.reading.stop(READER, session_id(1), at + timedelta(minutes=100))
    await photograph(family.reading, 1, 12, words=150)
    end = at + timedelta(hours=2)
    _ = await family.reading.complete_without_summary(READER, session_id(1), end)

    assert (await family.statistics_of_session(1))["reading_minutes"] == 100

    assert await family.reading.pages_complete(READER, session_id(1), "en") is None

    # 150 words at the usual speed of an account without a birth date.
    assert (await family.statistics_of_session(1))["reading_minutes"] == 1

    _ = await family.reading.state_reading_time(READER, session_id(1), 7)

    assert (await family.statistics_of_session(1))["reading_minutes"] == 7


@pytest.mark.requirement("STAT-015")
async def test_each_statistic_of_a_listed_reading_session_is_that_of_the_reader(
    family: Family, assessing: Assessing
) -> None:
    await assessing.answered(1, ("comprehension", "vocabulary"), wrong=1)

    found = await family.statistics_of_session(1)

    reader_gets = await family.reading.get(READER, session_id(1))
    assert isinstance(reader_gets, ReadingSessionView)
    assert reader_gets.quiz is not None
    assert reader_gets.quiz.score is not None
    assert found == {
        "reading_minutes": 20,
        "points": reader_gets.quiz.score.points,
        "understanding": 67,
        "right_inferential_answers": 100,
        "pages": 1,
        "reading_speed": 75,
        "unknown_words": 0,
    }


@pytest.mark.requirement("STAT-015")
async def test_before_the_answers_there_is_no_understanding_speed_or_share(
    family: Family, assessing: Assessing
) -> None:
    await assessing.assessed(1)

    found = await family.statistics_of_session(1)

    assert set(found) == {"reading_minutes", "points", "pages"}


@pytest.mark.requirement("STAT-015")
async def test_a_reading_session_that_was_not_understood_has_no_speed(
    family: Family, assessing: Assessing
) -> None:
    await assessing.answered(1, wrong=2)

    found = await family.statistics_of_session(1)

    assert found["understanding"] == 33
    assert "reading_speed" not in found


@pytest.mark.requirement("STAT-015")
async def test_without_inferential_questions_and_photos_there_is_no_share_and_no_page(
    family: Family, assessing: Assessing, book: Book
) -> None:
    await assessing.answered(1, goals=())
    await read(family.reading, book, 2)

    assert "right_inferential_answers" not in await family.statistics_of_session(1)
    assert set(await family.statistics_of_session(2)) == {"reading_minutes", "points"}


@pytest.mark.requirement("STAT-015")
@pytest.mark.parametrize(
    ("goals", "named", "told"),
    [
        (("vocabulary",), 2, 2),
        (("vocabulary",), 0, 0),
        (("vocabulary",), None, None),
        ((), 2, None),
    ],
    ids=["two named", "none named", "no search", "no goal"],
)
async def test_the_unknown_words_are_those_that_the_reader_looked_for(
    family: Family,
    book: Book,
    goals: tuple[Skill, ...],
    named: int | None,
    told: int | None,
) -> None:
    await worded(family.reading, book, 1, named, Looked(goals))

    assert (await family.statistics_of_session(1)).get("unknown_words") == told


@pytest.mark.requirement("STAT-015", "STAT-005")
async def test_one_without_a_day_has_the_date_of_its_start_in_utc_and_no_points(
    family: Family, book: Book
) -> None:
    at = datetime(2026, 3, 3, 1, 0, tzinfo=timezone(timedelta(hours=2)))
    async with family.database.begin() as work:
        assert await work.reading_sessions.add(Reading(session_id(1), READER, book.id, at))
    _ = await family.reading.stop(READER, session_id(1), at + timedelta(minutes=20))
    await hand_in(family.reading, 1, at + timedelta(hours=1))

    found = await family.session(1)

    assert found.day == date(2026, 3, 2)
    assert values(found.statistics) == {"reading_minutes": 20}


@pytest.mark.requirement("STAT-015")
async def test_one_paused_over_midnight_has_the_day_of_its_first_interval(
    family: Family, book: Book
) -> None:
    at = datetime(2026, 3, 2, 23, 40, tzinfo=UTC)
    _ = await family.reading.start(READER, session_id(1), book.id, at)
    intervals = [
        GivenInterval(at, at + timedelta(minutes=10)),
        GivenInterval(at + timedelta(minutes=30), at + timedelta(minutes=40)),
    ]
    _ = await family.reading.record_timer(READER, session_id(1), intervals)

    found = await family.session(1)

    assert (found.day, values(found.statistics)) == (date(2026, 3, 2), {"reading_minutes": 20})


@pytest.mark.requirement("STAT-018")
async def test_a_reader_without_a_book_has_no_books(family: Family) -> None:
    assert list(await family.books_of_reader()) == []


@pytest.mark.requirement("STAT-018")
async def test_a_book_that_is_read_has_its_page_and_the_statistics_of_the_reader(
    family: Family, book: Book
) -> None:
    await read(family.reading, book, 1, 11)

    found = await family.book_of_reader(book.id)

    reader = await family.stored(READER)
    assert (found.book, found.last_page, found.finished_at) == (book, 11, None)
    assert found.statistics == await family.statistics.book_progress(reader, book.id)
    assert (list(found.figures), list(found.usual_figures)) == ([], [])


@pytest.mark.requirement("STAT-018")
async def test_a_finished_book_has_the_reading_that_ended_with_its_last_finish(
    family: Family, book: Book
) -> None:
    await read(family.reading, book, 1, 12)
    assert await family.reading.finish_book(READER, book.id, start_of(2)) is None
    reader = await family.stored(READER)
    (finished,) = await family.statistics.finished_books(reader)

    found = await family.book_of_reader(book.id)

    assert (found.finished_at, found.last_page) == (start_of(2), None)
    assert found.statistics == finished.statistics

    # Started again and not handed in, it is still finished.
    _ = await record(family.reading, book, 3, 20)

    assert await family.book_of_reader(book.id) == found

    await hand_in(family.reading, 3, start_of(4))
    again = await family.book_of_reader(book.id)

    assert (again.finished_at, again.last_page) == (None, 20)
    assert again.statistics == await family.statistics.book_progress(reader, book.id)


@pytest.mark.requirement("STAT-018")
async def test_a_finished_book_without_a_reading_session_has_its_finish_and_nothing_else(
    family: Family, book: Book
) -> None:
    assert await family.reading.finish_book(READER, book.id, start_of(2)) is None

    found = await family.book_of_reader(book.id)

    assert (found.book, found.last_page, found.finished_at) == (book, None, start_of(2))
    assert [list(found.statistics), list(found.figures), list(found.usual_figures)] == [[], [], []]


@pytest.mark.requirement("STAT-018")
async def test_the_book_that_was_started_last_comes_first_and_the_unread_ones_last(
    family: Family, book: Book
) -> None:
    started_later = await family.add_book()
    unread = await family.add_book()
    added_last = await family.add_book()
    await read(family.reading, book, 1)
    _ = await record(family.reading, started_later, 2)

    found = [each.book for each in await family.books_of_reader()]

    assert found == [started_later, book, added_last, unread]


@pytest.mark.requirement("STAT-018", "ACC-012")
async def test_the_books_of_others_and_deleted_books_are_not_listed(
    family: Family, book: Book
) -> None:
    deleted = await family.add_book()
    _ = await family.add_book(PARENT)
    _ = await family.add_book(OTHER_READER)
    await read(family.reading, deleted, 1)
    assert await family.books.delete(await family.stored(READER), deleted.id) is None

    assert [each.book for each in await family.books_of_reader()] == [book]


@pytest.mark.requirement("STAT-016", "STAT-018")
async def test_the_figures_of_a_book_come_from_three_reading_sessions_of_the_latest_reading(
    family: Family, assessing: Assessing, book: Book
) -> None:
    goals: tuple[Skill, ...] = ("comprehension", "vocabulary")
    for nth in (1, 2):
        await assessing.answered(nth, goals, wrong=1)

    assert list((await family.book_of_reader(book.id)).figures) == []

    await assessing.answered(3, goals)
    found = (await family.book_of_reader(book.id)).figures

    assert values(found) == {"understanding": 78, "reading_speed": 75, "unknown_words_rate": 0}

    assert await family.reading.finish_book(READER, book.id, start_of(4)) is None

    assert (await family.book_of_reader(book.id)).figures == found

    await worded(family.reading, book, 5, 1)

    assert list((await family.book_of_reader(book.id)).figures) == []


@pytest.mark.requirement("STAT-016", "STAT-001")
async def test_reading_that_was_not_understood_counts_for_the_understanding_and_not_the_speed(
    family: Family, assessing: Assessing, book: Book
) -> None:
    for nth in (1, 2, 3):
        await assessing.answered(nth, wrong=2)

    found = (await family.book_of_reader(book.id)).figures

    assert values(found) == {"understanding": 33}


@pytest.mark.requirement("STAT-016", "STAT-018")
async def test_only_reading_sessions_with_a_search_and_a_page_count_for_the_rate(
    family: Family, book: Book
) -> None:
    await worded(family.reading, book, 1, 1)
    await worded(family.reading, book, 2, 1)
    await worded(family.reading, book, 3, None)
    await worded(family.reading, book, 4, 2, Looked(goals=()))
    await worded(family.reading, book, 5, 2, Looked(pages=()))

    assert list((await family.book_of_reader(book.id)).figures) == []

    await worded(family.reading, book, 6, 0)

    # 2 unknown words in 1800 words.
    assert values((await family.book_of_reader(book.id)).figures) == {"unknown_words_rate": 11}


@pytest.mark.requirement("STAT-017", "STAT-018")
async def test_the_usual_figures_come_from_other_books_of_the_same_language(
    family: Family, book: Book
) -> None:
    other = await family.add_book()
    dutch = await family.books.add(READER, "De vos en de raaf", "nl", 48)
    assert isinstance(dutch, Book)
    for nth in (1, 2):
        await worded(family.reading, book, nth, 6)
    # An earlier reading of the book itself, and then three more of it.
    assert await family.reading.finish_book(READER, book.id, start_of(3)) is None
    await worded(family.reading, book, 4, 6)
    for nth in (5, 6, 7):
        await worded(family.reading, dutch, nth, 3)
    for nth in (8, 9):
        await worded(family.reading, other, nth, 1)

    assert list((await family.book_of_reader(book.id)).usual_figures) == []

    await worded(family.reading, other, 10, 1)
    found = await family.book_of_reader(book.id)

    assert values(found.usual_figures) == {"unknown_words_rate": 17}
    # The one Dutch book is the only one of its language.
    assert list((await family.book_of_reader(dutch.id)).usual_figures) == []
