"""The streak of an account, and what a day in a streak earns, over the days of a reader."""

from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta, timezone
from uuid import UUID

import pytest

from dogear_adapters.fakes import MemoryDatabase, ScriptedPageReader
from dogear_application.books import BookUseCases
from dogear_application.ports import ReadPages
from dogear_application.reading import ReadingSessionView, ReadingUseCases
from dogear_application.rewards import RewardUseCases, Standing
from dogear_derived.score import Part
from dogear_derived.streak import Streak
from dogear_domain.accounts import Account, BirthDate
from dogear_domain.books import Book
from dogear_domain.identifiers import AccountId, BookId, ReadingSessionId, ScanId
from dogear_domain.reading import ReadPage

READER = AccountId(UUID(int=101))
OTHER_READER = AccountId(UUID(int=102))
PHOTO = b"\xff\xd8\xff\xe0 a page"
MINUTE = timedelta(minutes=1)


@pytest.fixture
def rewards(database: MemoryDatabase) -> RewardUseCases:
    return RewardUseCases(database=database)


async def account(database: MemoryDatabase, reader: AccountId = READER) -> Account:
    async with database.begin() as work:
        found = await work.accounts.account(reader)
    assert found is not None
    return found


async def add_book(books: BookUseCases) -> BookId:
    book = await books.add(READER, "The Fox and the Crow", "en", 48)
    assert isinstance(book, Book)
    return book.id


def session_id(nth: int) -> ReadingSessionId:
    return ReadingSessionId(UUID(int=200 + nth))


def at(day: int, hour: int, offset: int = 0) -> datetime:
    """A moment on this day of March 2026 where the reader is, `offset` hours ahead of UTC."""
    return datetime(2026, 3, day, hour, tzinfo=timezone(timedelta(hours=offset)))


def march(day: int) -> date:
    return date(2026, 3, day)


@dataclass(frozen=True, slots=True)
class Read:
    """A handed-in reading session without a photo. With `complete` its time is told."""

    nth: int
    start: datetime
    timer: timedelta = 20 * MINUTE
    reader: AccountId = READER
    complete: bool = True


async def read(reading: ReadingUseCases, book: BookId, given: Read) -> None:
    session, reader = session_id(given.nth), given.reader
    _ = await reading.start(reader, session, book, given.start)
    stopped = given.start + given.timer
    _ = await reading.stop(reader, session, stopped)
    _ = await reading.complete_without_summary(reader, session, stopped)
    if given.complete:
        assert await reading.pages_complete(reader, session, "en") is None


async def parts(reading: ReadingUseCases, nth: int) -> tuple[Part, ...]:
    found = await reading.get(READER, session_id(nth))
    assert isinstance(found, ReadingSessionView)
    assert found.quiz is not None
    assert found.quiz.score is not None
    return tuple(found.quiz.score.parts)


async def extra(reading: ReadingUseCases, nth: int) -> int:
    return sum(part.points for part in await parts(reading, nth) if part.key == "streak")


async def standing(
    rewards: RewardUseCases, database: MemoryDatabase, reader: AccountId = READER
) -> Standing:
    return await rewards.standing(await account(database, reader))


async def streak(rewards: RewardUseCases, database: MemoryDatabase) -> Streak | None:
    return (await standing(rewards, database)).streak


@pytest.mark.requirement("STREAK-001")
@pytest.mark.usefixtures("with_readers")
async def test_without_a_reading_session_there_is_no_streak(
    rewards: RewardUseCases, database: MemoryDatabase
) -> None:
    assert await standing(rewards, database) == Standing(0, None)


@pytest.mark.requirement("STREAK-001")
@pytest.mark.parametrize(
    ("timers", "expected"),
    [
        ((7, 7), None),
        ((14, 14), Streak(1, march(14))),
        ((15, 5), Streak(1, march(14))),
        ((5, 15), Streak(1, march(14))),
        ((15, 15), Streak(1, march(14))),
    ],
)
async def test_the_reading_times_of_a_day_make_it_a_streak_day_from_15_minutes_together(
    reading: ReadingUseCases,
    books: BookUseCases,
    database: MemoryDatabase,
    timers: tuple[int, int],
    expected: Streak | None,
) -> None:
    book = await add_book(books)

    for nth, timer in enumerate(timers, start=1):
        await read(reading, book, Read(nth, at(14, 10 + nth), timer=timer * MINUTE))

    assert await streak(RewardUseCases(database), database) == expected


@pytest.mark.requirement("STREAK-001")
@pytest.mark.requirement("SCORE-007")
async def test_two_short_reading_sessions_continue_a_streak_together(
    reading: ReadingUseCases,
    books: BookUseCases,
    rewards: RewardUseCases,
    database: MemoryDatabase,
) -> None:
    book = await add_book(books)
    await read(reading, book, Read(1, at(14, 10)))
    await read(reading, book, Read(2, at(15, 8), timer=8 * MINUTE))
    await read(reading, book, Read(3, at(15, 18), timer=8 * MINUTE))

    assert [await extra(reading, nth) for nth in (1, 2, 3)] == [0, 0, 5]
    assert await streak(rewards, database) == Streak(2, march(15))


@pytest.mark.requirement("STREAK-001")
async def test_a_stated_reading_time_counts_in_place_of_the_timer(
    reading: ReadingUseCases,
    books: BookUseCases,
    rewards: RewardUseCases,
    database: MemoryDatabase,
) -> None:
    await read(reading, await add_book(books), Read(1, at(14, 10)))

    _ = await reading.state_reading_time(READER, session_id(1), 10)

    assert await streak(rewards, database) is None


@pytest.mark.requirement("STREAK-001")
async def test_a_reading_session_of_another_account_or_without_a_day_counts_for_nothing(
    reading: ReadingUseCases,
    books: BookUseCases,
    rewards: RewardUseCases,
    database: MemoryDatabase,
) -> None:
    book = await add_book(books)
    database.link(book, OTHER_READER)
    await read(reading, book, Read(1, at(14, 8), reader=OTHER_READER))
    await read(reading, book, Read(2, at(14, 9)))
    sessions = database.state.sessions
    sessions[session_id(2)] = replace(sessions[session_id(2)], day=None)

    assert await streak(rewards, database) is None


@pytest.mark.requirement("STREAK-001")
async def test_a_reading_session_that_is_not_handed_in_counts(
    reading: ReadingUseCases,
    books: BookUseCases,
    rewards: RewardUseCases,
    database: MemoryDatabase,
) -> None:
    book = await add_book(books)
    _ = await reading.start(READER, session_id(1), book, at(14, 10))
    _ = await reading.stop(READER, session_id(1), at(14, 11))

    assert await streak(rewards, database) == Streak(1, march(14))


@pytest.mark.requirement("STREAK-001")
async def test_two_reading_sessions_of_one_utc_date_count_for_their_own_days(
    reading: ReadingUseCases,
    books: BookUseCases,
    rewards: RewardUseCases,
    database: MemoryDatabase,
) -> None:
    book = await add_book(books)

    # 14:00 on the 14th in UTC, which is the 15th twelve hours ahead.
    await read(reading, book, Read(1, at(14, 10)))
    await read(reading, book, Read(2, at(15, 2, offset=12)))

    assert await streak(rewards, database) == Streak(2, march(15))


@pytest.mark.requirement("STREAK-001")
async def test_a_reading_session_over_midnight_counts_for_the_day_of_its_start(
    reading: ReadingUseCases,
    books: BookUseCases,
    rewards: RewardUseCases,
    database: MemoryDatabase,
) -> None:
    start = at(14, 23) + 50 * MINUTE

    await read(reading, await add_book(books), Read(1, start))

    assert await streak(rewards, database) == Streak(1, march(14))


@pytest.mark.requirement("STREAK-001")
@pytest.mark.requirement("SCORE-005")
async def test_a_parent_gets_the_streak_of_their_own_reading(
    reading: ReadingUseCases,
    books: BookUseCases,
    rewards: RewardUseCases,
    database: MemoryDatabase,
) -> None:
    book = await add_book(books)
    database.link(book, OTHER_READER)
    parent = replace(await account(database, OTHER_READER), role="parent")
    await read(reading, book, Read(1, at(13, 10)))
    await read(reading, book, Read(2, at(14, 10), reader=OTHER_READER))

    assert await rewards.standing(parent) == Standing(40, Streak(1, march(14)))


@pytest.mark.requirement("STREAK-001")
@pytest.mark.requirement("SPEED-002")
async def test_a_day_counts_by_the_timer_while_the_time_waits_for_photos(
    reading: ReadingUseCases,
    books: BookUseCases,
    rewards: RewardUseCases,
    database: MemoryDatabase,
) -> None:
    await read(reading, await add_book(books), Read(1, at(14, 10), complete=False))
    waiting = await streak(rewards, database)

    assert await reading.pages_complete(READER, session_id(1), "en") is None

    assert (waiting, await streak(rewards, database)) == (
        Streak(1, march(14)),
        Streak(1, march(14)),
    )


@pytest.mark.requirement("STREAK-001")
@pytest.mark.requirement("SPEED-002")
async def test_a_day_counts_by_the_timer_before_the_pages_are_read(
    reading: ReadingUseCases,
    books: BookUseCases,
    rewards: RewardUseCases,
    database: MemoryDatabase,
) -> None:
    async with database.begin() as work:
        await work.accounts.set_tier(READER, BirthDate(date(2018, 1, 1)), None)
    await read(reading, await add_book(books), Read(1, at(14, 10), complete=False))
    waiting = await streak(rewards, database)
    page_reader = reading.page_reader
    assert isinstance(page_reader, ScriptedPageReader)
    page = ReadPage(number=12, text="ox " * 2000, framing="whole", legibility="clear")
    page_reader.answer = ReadPages(pages=[page], model="a-model")

    scan = ScanId(UUID(int=900))
    _ = await reading.scan(READER, session_id(1), scan, PHOTO, at(14, 12))

    assert (waiting, await streak(rewards, database)) == (
        Streak(1, march(14)),
        Streak(1, march(14)),
    )


@pytest.mark.requirement("SCORE-007")
async def test_the_first_reading_session_of_15_minutes_on_the_day_after_a_streak_day_earns_extra(
    reading: ReadingUseCases,
    books: BookUseCases,
    rewards: RewardUseCases,
    database: MemoryDatabase,
) -> None:
    book = await add_book(books)
    await read(reading, book, Read(1, at(14, 10)))
    await read(reading, book, Read(2, at(15, 8), timer=8 * MINUTE))
    await read(reading, book, Read(3, at(15, 14), timer=15 * MINUTE))
    await read(reading, book, Read(4, at(15, 18), timer=15 * MINUTE))

    assert await parts(reading, 1) == (Part("reading", 40),)
    assert await parts(reading, 2) == (Part("reading", 16),)
    assert await parts(reading, 3) == (Part("reading", 30), Part("streak", 5))
    assert await parts(reading, 4) == (Part("reading", 14, limited=True),)
    assert await standing(rewards, database) == Standing(105, Streak(2, march(15)))


@pytest.mark.requirement("SCORE-007")
async def test_the_extra_does_not_grow(reading: ReadingUseCases, books: BookUseCases) -> None:
    book = await add_book(books)

    for nth, day in enumerate((14, 15, 16), start=1):
        await read(reading, book, Read(nth, at(day, 10)))

    assert [await extra(reading, nth) for nth in (1, 2, 3)] == [0, 5, 5]


@pytest.mark.requirement("SCORE-007")
async def test_a_missed_day_costs_the_extra_of_the_day_after_it_only(
    reading: ReadingUseCases,
    books: BookUseCases,
    rewards: RewardUseCases,
    database: MemoryDatabase,
) -> None:
    book = await add_book(books)

    for nth, day in enumerate((10, 12, 13), start=1):
        await read(reading, book, Read(nth, at(day, 10)))

    assert [await extra(reading, nth) for nth in (1, 2, 3)] == [0, 0, 5]
    assert await streak(rewards, database) == Streak(2, march(13))


@pytest.mark.requirement("SCORE-007")
@pytest.mark.parametrize(("evening", "expected"), [(3, 0), (8, 5)])
async def test_the_day_before_counts_by_its_reading_sessions_together(
    reading: ReadingUseCases, books: BookUseCases, evening: int, expected: int
) -> None:
    one, other = await add_book(books), await add_book(books)
    await read(reading, one, Read(1, at(14, 8), timer=8 * MINUTE))
    await read(reading, other, Read(2, at(14, 18), timer=evening * MINUTE))

    await read(reading, one, Read(3, at(15, 10)))

    assert await extra(reading, 3) == expected


@pytest.mark.requirement("SCORE-007")
@pytest.mark.parametrize("offset", [-10, 0, 10])
async def test_the_days_are_those_where_the_reader_is(
    reading: ReadingUseCases, books: BookUseCases, offset: int
) -> None:
    book = await add_book(books)

    await read(reading, book, Read(1, at(14, 23, offset)))
    await read(reading, book, Read(2, at(15, 0, offset) + 30 * MINUTE))

    assert await extra(reading, 2) == 5


@pytest.mark.requirement("SCORE-005")
@pytest.mark.requirement("SCORE-007")
async def test_a_reading_session_that_arrives_late_joins_two_streaks(
    reading: ReadingUseCases,
    books: BookUseCases,
    rewards: RewardUseCases,
    database: MemoryDatabase,
) -> None:
    book = await add_book(books)
    await read(reading, book, Read(1, at(14, 10)))
    await read(reading, book, Read(3, at(16, 10)))
    before = await standing(rewards, database)

    await read(reading, book, Read(2, at(15, 10)))

    after = await standing(rewards, database)
    assert (before, after) == (
        Standing(80, Streak(1, march(16))),
        Standing(130, Streak(3, march(16))),
    )
    assert [await extra(reading, nth) for nth in (1, 2, 3)] == [0, 5, 5]


@pytest.mark.requirement("SCORE-005")
@pytest.mark.requirement("SCORE-007")
async def test_a_late_reading_session_that_started_first_takes_over_the_extra_of_its_day(
    reading: ReadingUseCases,
    books: BookUseCases,
    rewards: RewardUseCases,
    database: MemoryDatabase,
) -> None:
    book = await add_book(books)
    await read(reading, book, Read(1, at(14, 10)))
    await read(reading, book, Read(2, at(15, 18)))
    before = (await standing(rewards, database)).balance

    await read(reading, book, Read(3, at(15, 8)))

    assert [await extra(reading, nth) for nth in (3, 2)] == [5, 0]
    assert (await standing(rewards, database)).balance >= before


@pytest.mark.requirement("SCORE-005")
@pytest.mark.requirement("SCORE-007")
async def test_a_corrected_fact_takes_the_extra_of_the_days_that_rest_on_it(
    reading: ReadingUseCases,
    books: BookUseCases,
    rewards: RewardUseCases,
    database: MemoryDatabase,
) -> None:
    book = await add_book(books)
    for nth, day in enumerate((14, 15, 16), start=1):
        await read(reading, book, Read(nth, at(day, 10)))

    _ = await reading.state_reading_time(READER, session_id(2), 10)

    assert [await extra(reading, nth) for nth in (1, 2, 3)] == [0, 0, 0]
    assert await standing(rewards, database) == Standing(100, Streak(1, march(16)))


@pytest.mark.requirement("SCORE-005")
@pytest.mark.requirement("SCORE-007")
async def test_a_deleted_book_takes_the_streak_days_of_its_reading_sessions(
    reading: ReadingUseCases,
    books: BookUseCases,
    rewards: RewardUseCases,
    database: MemoryDatabase,
) -> None:
    one, other = await add_book(books), await add_book(books)
    await read(reading, one, Read(1, at(14, 10)))
    await read(reading, other, Read(2, at(15, 10)))
    await read(reading, one, Read(3, at(16, 10)))

    assert await books.delete(await account(database), other) is None

    assert [await extra(reading, nth) for nth in (1, 3)] == [0, 0]
    assert await standing(rewards, database) == Standing(80, Streak(1, march(16)))


@pytest.mark.requirement("SCORE-005")
@pytest.mark.requirement("SCORE-007")
async def test_the_balance_with_streaks_is_the_sum_of_the_scores_read_one_at_a_time(
    reading: ReadingUseCases,
    books: BookUseCases,
    rewards: RewardUseCases,
    database: MemoryDatabase,
) -> None:
    book = await add_book(books)
    # Days in a row, a gap, and several short reading sessions a day, some still waiting.
    days = (1, 1, 2, 2, 3, 3, 3, 6, 7, 7, 8, 9)
    for nth, day in enumerate(days, start=1):
        given = Read(nth, at(day, 8 + nth), timer=(6 + nth) * MINUTE, complete=nth % 5 != 0)
        await read(reading, book, given)

    singles = [await parts(reading, nth) for nth in range(1, len(days) + 1)]

    assert any(part.key == "streak" for each in singles for part in each)
    assert (await standing(rewards, database)).balance == sum(
        part.points for each in singles for part in each
    )


@pytest.mark.requirement("STREAK-001")
async def test_the_first_day_of_the_calendar_has_no_day_before(
    reading: ReadingUseCases, books: BookUseCases
) -> None:
    start = datetime(1, 1, 1, 10, tzinfo=UTC)

    await read(reading, await add_book(books), Read(1, start))

    assert await extra(reading, 1) == 0
