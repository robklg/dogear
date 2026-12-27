"""A reading session with several reading intervals, over the use cases."""

from collections.abc import Sequence
from datetime import date, datetime, timedelta, timezone
from itertools import permutations
from uuid import UUID

import pytest

from dogear_adapters.fakes import (
    FixedClock,
    MemoryDatabase,
    ScriptedPageReader,
    ScriptedReteller,
)
from dogear_application.bookmarks import BookmarkUseCases
from dogear_application.books import BookUseCases
from dogear_application.ports import ReadPages
from dogear_application.reading import ReadingSessionView, ReadingUseCases, Timed
from dogear_application.rewards import RewardUseCases, ThemeUseCases
from dogear_application.statistics import StatisticsUseCases
from dogear_derived.score import Part
from dogear_derived.statistics import DayRead
from dogear_derived.streak import Streak
from dogear_domain.accounts import Account, BirthDate
from dogear_domain.books import Book
from dogear_domain.identifiers import AccountId, BookId, ReadingSessionId, ScanId
from dogear_domain.reading import GivenInterval, Reading, ReadPage, intervals_of
from dogear_domain.rejection import Rejected

READER = AccountId(UUID(int=101))
OTHER_READER = AccountId(UUID(int=102))
PHOTO = b"\xff\xd8\xff\xe0 a page"
MINUTE = timedelta(minutes=1)
# Eight years old: 100 words a minute.
EIGHT = date(2018, 1, 1)


@pytest.fixture
def rewards(database: MemoryDatabase) -> RewardUseCases:
    return RewardUseCases(database=database)


@pytest.fixture
def statistics(database: MemoryDatabase) -> StatisticsUseCases:
    return StatisticsUseCases(database=database)


def at(day: int, hour: int, minute: int = 0) -> datetime:
    """A moment on this day of March 2026 where the reader is."""
    return datetime(2026, 3, day, hour, minute, tzinfo=timezone(timedelta(hours=1)))


def march(day: int) -> date:
    return date(2026, 3, day)


def session_id(nth: int) -> ReadingSessionId:
    return ReadingSessionId(UUID(int=200 + nth))


def between(start: datetime, minutes: int) -> GivenInterval:
    return GivenInterval(start, start + minutes * MINUTE)


def running(start: datetime) -> GivenInterval:
    return GivenInterval(start, None)


async def account(database: MemoryDatabase, reader: AccountId = READER) -> Account:
    async with database.begin() as work:
        found = await work.accounts.account(reader)
    assert found is not None
    return found


async def add_book(books: BookUseCases, language: str = "en") -> BookId:
    book = await books.add(READER, "The Fox and the Crow", language, 48)
    assert isinstance(book, Book)
    return book.id


async def timed(
    reading: ReadingUseCases, book: BookId, nth: int, *intervals: GivenInterval
) -> ReadingSessionView:
    """A reading session that is not handed in, with these reading intervals."""
    session = session_id(nth)
    _ = await reading.start(READER, session, book, intervals[0].started_at)
    found = await reading.record_timer(READER, session, intervals)
    assert isinstance(found, ReadingSessionView)
    return found


async def handed_in(
    reading: ReadingUseCases,
    book: BookId,
    nth: int,
    *intervals: GivenInterval,
    told: bool = True,
) -> None:
    """A handed-in reading session without a photo. With `told` its time is told."""
    session = session_id(nth)
    _ = await timed(reading, book, nth, *intervals)
    stopped = intervals[-1].stopped_at
    assert stopped is not None
    found = await reading.complete_without_summary(READER, session, stopped)
    assert isinstance(found, ReadingSessionView)
    if told:
        assert await reading.pages_complete(READER, session, "en") is None


async def view(reading: ReadingUseCases, nth: int) -> ReadingSessionView:
    found = await reading.get(READER, session_id(nth))
    assert isinstance(found, ReadingSessionView)
    return found


async def parts(reading: ReadingUseCases, nth: int) -> tuple[Part, ...]:
    quiz = (await view(reading, nth)).quiz
    assert quiz is not None
    assert quiz.score is not None
    return tuple(quiz.score.parts)


async def extra(reading: ReadingUseCases, nth: int) -> int:
    return sum(part.points for part in await parts(reading, nth) if part.key == "streak")


async def streak(rewards: RewardUseCases, database: MemoryDatabase) -> Streak | None:
    return (await rewards.standing(await account(database))).streak


async def days(statistics: StatisticsUseCases, database: MemoryDatabase) -> Sequence[DayRead]:
    return await statistics.days_over_time(await account(database))


def pages(reading: ReadingUseCases, words: int) -> None:
    """The page reader answers each photo with one page of this many words."""
    page_reader = reading.page_reader
    assert isinstance(page_reader, ScriptedPageReader)
    page = ReadPage(number=12, text="ox " * words, framing="whole", legibility="clear")
    page_reader.answer = ReadPages(pages=[page], model="a-model")


async def photograph(reading: ReadingUseCases, nth: int) -> None:
    _ = await reading.scan(READER, session_id(nth), ScanId(UUID(int=900 + nth)), PHOTO, at(14, 20))


async def set_age(database: MemoryDatabase, born: date) -> None:
    async with database.begin() as work:
        await work.accounts.set_tier(READER, BirthDate(born), None)


@pytest.mark.requirement("SES-004")
async def test_the_timer_of_another_account_is_unknown(
    reading: ReadingUseCases, books: BookUseCases
) -> None:
    _ = await timed(reading, await add_book(books), 1, between(at(14, 10), 10))

    found = await reading.record_timer(OTHER_READER, session_id(1), [between(at(14, 10), 20)])

    assert found == Rejected("reading_session_unknown")


@pytest.mark.requirement("SES-017")
async def test_a_hand_in_brings_the_intervals_that_the_core_server_lacks(
    reading: ReadingUseCases, books: BookUseCases
) -> None:
    session = session_id(1)
    _ = await reading.start(READER, session, await add_book(books), at(14, 10))
    lacked = [between(at(14, 10), 10), between(at(14, 11), 5)]

    refused = await reading.submit_summary(READER, Timed(session, lacked), " ", at(14, 12))
    unchanged = (await view(reading, 1)).session

    assert refused == Rejected("summary_blank")
    assert isinstance(unchanged, Reading)
    assert unchanged.pauses == ()

    completed = await reading.complete_without_summary(READER, Timed(session, lacked), at(14, 12))
    repeated = await reading.complete_without_summary(READER, Timed(session, lacked), at(14, 12))

    assert isinstance(completed, ReadingSessionView)
    assert repeated == completed
    assert [each.stopped_at for each in intervals_of(completed.session)] == [
        at(14, 10, 10),
        at(14, 11, 5),
    ]


@pytest.mark.requirement("SCAN-003")
async def test_the_pages_of_a_reading_session_are_counted_while_the_reader_reads_on(
    reading: ReadingUseCases, books: BookUseCases
) -> None:
    _ = await timed(reading, await add_book(books), 1, between(at(14, 10), 10), running(at(14, 11)))
    pages(reading, 100)

    await photograph(reading, 1)

    assert (await view(reading, 1)).words_read == 100


@pytest.mark.requirement("STREAK-001")
async def test_an_ended_interval_counts_before_the_hand_in_and_a_running_one_does_not(
    reading: ReadingUseCases,
    books: BookUseCases,
    rewards: RewardUseCases,
    database: MemoryDatabase,
) -> None:
    book = await add_book(books)
    _ = await timed(reading, book, 1, running(at(14, 10)))
    before = await streak(rewards, database)

    _ = await reading.record_timer(
        READER, session_id(1), [between(at(14, 10), 15), running(at(14, 11))]
    )

    assert (before, await streak(rewards, database)) == (None, Streak(1, march(14)))


@pytest.mark.requirement("STREAK-001")
async def test_a_handed_in_and_an_unfinished_reading_session_of_one_day_add_up(
    reading: ReadingUseCases,
    books: BookUseCases,
    rewards: RewardUseCases,
    database: MemoryDatabase,
) -> None:
    book = await add_book(books)
    await handed_in(reading, book, 1, between(at(14, 10), 8))
    _ = await timed(reading, book, 2, between(at(14, 12), 7))

    assert await streak(rewards, database) == Streak(1, march(14))


@pytest.mark.requirement("SES-020")
async def test_a_day_stands_at_the_hand_in_while_photos_can_still_come(
    reading: ReadingUseCases,
    books: BookUseCases,
    rewards: RewardUseCases,
    statistics: StatisticsUseCases,
    database: MemoryDatabase,
) -> None:
    await handed_in(reading, await add_book(books), 1, between(at(14, 10), 20), told=False)

    assert await streak(rewards, database) == Streak(1, march(14))
    assert await days(statistics, database) == [DayRead(march(14), 20)]


@pytest.mark.requirement("SES-020")
async def test_a_stated_time_under_15_minutes_takes_the_day_back_at_once(
    reading: ReadingUseCases,
    books: BookUseCases,
    rewards: RewardUseCases,
    statistics: StatisticsUseCases,
    database: MemoryDatabase,
) -> None:
    await handed_in(reading, await add_book(books), 1, between(at(14, 10), 20), told=False)

    _ = await reading.state_reading_time(READER, session_id(1), 14)

    assert await streak(rewards, database) is None
    assert await days(statistics, database) == [DayRead(march(14), 14)]


@pytest.mark.requirement("SES-020")
async def test_a_likely_time_under_15_minutes_takes_the_day_back_once_the_pages_are_complete(
    reading: ReadingUseCases,
    books: BookUseCases,
    rewards: RewardUseCases,
    database: MemoryDatabase,
) -> None:
    await set_age(database, EIGHT)
    await handed_in(reading, await add_book(books), 1, between(at(14, 10), 20), told=False)
    pages(reading, 500)
    await photograph(reading, 1)
    waiting = await streak(rewards, database)

    assert await reading.pages_complete(READER, session_id(1), "en") is None

    assert (waiting, await streak(rewards, database)) == (Streak(1, march(14)), None)


@pytest.mark.requirement("SCORE-007", "SES-020")
async def test_the_extra_of_a_day_waits_for_the_reading_time(
    reading: ReadingUseCases, books: BookUseCases
) -> None:
    book = await add_book(books)
    await handed_in(reading, book, 1, between(at(14, 10), 20))
    await handed_in(reading, book, 2, between(at(15, 10), 20), told=False)
    waiting = await extra(reading, 2)

    assert await reading.pages_complete(READER, session_id(2), "en") is None

    assert (waiting, await extra(reading, 2)) == (0, 5)


@pytest.mark.requirement("SCORE-007", "SES-020")
async def test_a_day_before_that_counts_by_an_unfinished_reading_session_gives_the_extra(
    reading: ReadingUseCases, books: BookUseCases
) -> None:
    book = await add_book(books)
    _ = await timed(reading, book, 1, between(at(14, 10), 20))

    await handed_in(reading, book, 2, between(at(15, 10), 20))

    assert await extra(reading, 2) == 5


@pytest.mark.requirement("SCORE-007", "SCORE-005")
async def test_a_reading_session_that_read_on_takes_over_the_extra_only_at_its_hand_in(
    reading: ReadingUseCases,
    books: BookUseCases,
    rewards: RewardUseCases,
    database: MemoryDatabase,
) -> None:
    book = await add_book(books)
    await handed_in(reading, book, 1, between(at(14, 10), 20))
    first = between(at(15, 8), 5)
    _ = await timed(reading, book, 2, first)
    await handed_in(reading, book, 3, between(at(15, 10), 15))
    before = (await rewards.standing(await account(database))).balance

    read_on = [first, between(at(15, 14), 10)]
    _ = await reading.record_timer(READER, session_id(2), read_on)
    assert await extra(reading, 3) == 5
    assert (await rewards.standing(await account(database))).balance == before

    _ = await reading.complete_without_summary(READER, session_id(2), at(15, 15))
    assert await reading.pages_complete(READER, session_id(2), "en") is None

    assert (await extra(reading, 2), await extra(reading, 3)) == (5, 0)
    assert (await rewards.standing(await account(database))).balance >= before


@pytest.mark.requirement("SCORE-007", "SCORE-005")
async def test_a_hand_in_that_waits_for_its_reading_time_takes_the_extra_from_no_other(
    reading: ReadingUseCases,
    books: BookUseCases,
    rewards: RewardUseCases,
    database: MemoryDatabase,
) -> None:
    book = await add_book(books)
    await handed_in(reading, book, 1, between(at(14, 10), 20))
    _ = await timed(reading, book, 2, between(at(15, 8), 20))
    await handed_in(reading, book, 3, between(at(15, 10), 20))
    before = (await rewards.standing(await account(database))).balance

    _ = await reading.complete_without_summary(READER, session_id(2), at(15, 15))
    waiting = (await rewards.standing(await account(database))).balance

    assert (await extra(reading, 2), await extra(reading, 3)) == (0, 5)
    assert waiting >= before

    assert await reading.pages_complete(READER, session_id(2), "en") is None

    assert (await extra(reading, 2), await extra(reading, 3)) == (5, 0)
    assert (await rewards.standing(await account(database))).balance >= waiting


@pytest.mark.requirement("SCORE-003", "SCORE-007")
async def test_a_reading_session_over_two_days_earns_for_each_of_them(
    reading: ReadingUseCases, books: BookUseCases
) -> None:
    book = await add_book(books)
    await handed_in(reading, book, 1, between(at(13, 10), 20))

    await handed_in(reading, book, 2, between(at(14, 10), 40), between(at(15, 10), 20))

    assert await parts(reading, 2) == (
        Part("reading", 100, limited=True),
        Part("streak", 10),
    )


@pytest.mark.requirement("STREAK-001", "SCORE-005")
async def test_a_discard_takes_back_the_day_and_the_extra_that_rested_on_it(
    reading: ReadingUseCases,
    books: BookUseCases,
    rewards: RewardUseCases,
    database: MemoryDatabase,
) -> None:
    book = await add_book(books)
    _ = await timed(reading, book, 1, between(at(14, 10), 20))
    await handed_in(reading, book, 2, between(at(15, 10), 20))
    assert await streak(rewards, database) == Streak(2, march(15))

    assert await reading.discard(READER, session_id(1)) is None

    standing = await rewards.standing(await account(database))
    assert (standing.streak, standing.balance, await extra(reading, 2)) == (
        Streak(1, march(15)),
        40,
        0,
    )


@pytest.mark.requirement("THEME-003")
async def test_a_streak_day_of_an_unfinished_reading_session_counts_for_a_theme(
    reading: ReadingUseCases,
    books: BookUseCases,
    clock: FixedClock,
    database: MemoryDatabase,
) -> None:
    book = await add_book(books)
    for nth, day in enumerate((12, 13, 14), start=1):
        _ = await timed(reading, book, nth, between(at(day, 10), 15))

    themes = await ThemeUseCases(database, clock).of_account(await account(database))

    reached = {
        each.condition.kind: each.condition.reached for each in themes.themes if each.condition
    }
    assert reached["streak_days"] == 3


@pytest.mark.requirement("SCORE-002", "SCORE-005", "SCORE-007")
async def test_the_balance_is_the_sum_of_the_scores_in_whatever_order_they_are_handed_in(
    reading: ReadingUseCases,
    books: BookUseCases,
    rewards: RewardUseCases,
    database: MemoryDatabase,
) -> None:
    book = await add_book(books)
    given: list[tuple[int, tuple[GivenInterval, ...], bool]] = [
        (1, (between(at(1, 10), 16),), True),
        (2, (between(at(1, 12), 9), between(at(2, 9), 9)), False),
        (3, (between(at(2, 8), 8), between(at(3, 8), 20)), True),
    ]
    for nth, intervals, _ in given:
        _ = await timed(reading, book, nth, *intervals)
    assert (await rewards.standing(await account(database))).balance == 0

    balances: set[int] = set()
    start = database.state.copy()
    for order in permutations(given):
        database.state = start.copy()
        for nth, intervals, told in order:
            await handed_in(reading, book, nth, *intervals, told=told)
        singles = [await parts(reading, nth) for nth, _, _ in given]
        balance = (await rewards.standing(await account(database))).balance
        assert balance == sum(part.points for each in singles for part in each)
        balances.add(balance)

    assert len(balances) == 1


@pytest.mark.requirement("SPEED-002", "SPEED-003")
async def test_a_long_pause_does_not_make_a_timer_look_forgotten(
    reading: ReadingUseCases, books: BookUseCases, database: MemoryDatabase
) -> None:
    await set_age(database, EIGHT)
    book = await add_book(books)
    await handed_in(reading, book, 1, between(at(14, 10), 5), between(at(14, 12), 5), told=False)
    pages(reading, 1000)
    await photograph(reading, 1)
    assert await reading.pages_complete(READER, session_id(1), "en") is None

    quiz = (await view(reading, 1)).quiz

    assert quiz is not None
    assert quiz.reading_time is not None
    assert (quiz.reading_time.counted, quiz.reading_time.asked) == (10 * MINUTE, False)


@pytest.mark.requirement("SES-009")
async def test_the_bookmark_takes_the_last_stop_and_the_minutes_of_the_timer(
    reading: ReadingUseCases, books: BookUseCases, database: MemoryDatabase
) -> None:
    await handed_in(
        reading, await add_book(books), 1, between(at(14, 10), 5), between(at(14, 12), 5)
    )

    (found,) = await BookmarkUseCases(database, ScriptedReteller()).of_reader(READER)

    assert (found.session.stopped_at, found.timer_minutes) == (at(14, 12, 5), 10)


@pytest.mark.requirement("STAT-012")
async def test_the_days_read_hold_handed_in_and_unfinished_reading_sessions(
    reading: ReadingUseCases,
    books: BookUseCases,
    statistics: StatisticsUseCases,
    database: MemoryDatabase,
) -> None:
    english, dutch = await add_book(books), await add_book(books, "nl")
    assert await days(statistics, database) == []
    await handed_in(reading, english, 1, between(at(13, 10), 10))
    _ = await timed(reading, dutch, 2, between(at(13, 12), 5), between(at(14, 10), 7))
    _ = await timed(reading, dutch, 3, running(at(15, 10)))

    assert await days(statistics, database) == [DayRead(march(13), 15), DayRead(march(14), 7)]
    other = await statistics.days_over_time(await account(database, OTHER_READER))
    assert other == []


@pytest.mark.requirement("STAT-012", "STAT-004")
async def test_an_unfinished_reading_session_is_in_the_days_read_and_not_over_time(
    reading: ReadingUseCases,
    books: BookUseCases,
    statistics: StatisticsUseCases,
    database: MemoryDatabase,
) -> None:
    _ = await timed(reading, await add_book(books), 1, between(at(14, 10), 5))

    assert await days(statistics, database) == [DayRead(march(14), 5)]
    assert await statistics.over_time(await account(database)) == []


@pytest.mark.requirement("SES-006", "SES-007")
async def test_a_discard_deletes_the_reading_intervals(
    reading: ReadingUseCases, books: BookUseCases
) -> None:
    intervals = [between(at(14, 10), 5), between(at(14, 11), 5)]
    _ = await timed(reading, await add_book(books), 1, *intervals)
    (listed,) = await reading.unfinished(READER)
    assert len(intervals_of(listed.session)) == 2

    assert await reading.discard(READER, session_id(1)) is None

    assert await reading.unfinished(READER) == []
    found = await reading.record_timer(READER, session_id(1), intervals)
    assert found == Rejected("reading_session_unknown")
