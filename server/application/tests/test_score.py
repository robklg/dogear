"""The score of each reading session over the days of a reader, and the balance."""

from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta, timezone
from uuid import UUID

import pytest

from dogear_adapters.fakes import MemoryDatabase, ScriptedPageReader
from dogear_application.assessment import AssessmentUseCases
from dogear_application.books import BookUseCases
from dogear_application.ports import ReadPages
from dogear_application.reading import ReadingSessionView, ReadingUseCases
from dogear_application.rewards import RewardUseCases
from dogear_derived.score import Part, Score
from dogear_domain.accounts import Account, BirthDate
from dogear_domain.books import Book
from dogear_domain.identifiers import AccountId, BookId, ReadingSessionId, ScanId
from dogear_domain.reading import ReadPage

READER = AccountId(UUID(int=101))
OTHER_READER = AccountId(UUID(int=102))
PHOTO = b"\xff\xd8\xff\xe0 a page"
MINUTE = timedelta(minutes=1)
# Eight years old: 100 words a minute.
EIGHT = date(2018, 1, 1)


@pytest.fixture
def rewards(database: MemoryDatabase) -> RewardUseCases:
    return RewardUseCases(database=database)


async def account(database: MemoryDatabase, reader: AccountId = READER) -> Account:
    async with database.begin() as work:
        found = await work.accounts.account(reader)
    assert found is not None
    return found


async def set_age(database: MemoryDatabase, born: date | None) -> None:
    async with database.begin() as work:
        await work.accounts.set_tier(READER, None if born is None else BirthDate(born), None)


async def add_book(books: BookUseCases, reader: AccountId = READER) -> BookId:
    book = await books.add(reader, "The Fox and the Crow", "en", 48)
    assert isinstance(book, Book)
    return book.id


def session_id(nth: int) -> ReadingSessionId:
    return ReadingSessionId(UUID(int=200 + nth))


def at(day: int, hour: int, offset: int = 0) -> datetime:
    """A moment on this day of March 2026 where the reader is, `offset` hours ahead of UTC."""
    return datetime(2026, 3, day, hour, tzinfo=timezone(timedelta(hours=offset)))


@dataclass(frozen=True, slots=True)
class Read:
    """A handed-in reading session without a photo. With `complete` its time is told."""

    nth: int
    start: datetime
    timer: int = 20
    reader: AccountId = READER
    summary: str | None = None
    complete: bool = True


async def read(reading: ReadingUseCases, book: BookId, given: Read) -> None:
    session, reader = session_id(given.nth), given.reader
    _ = await reading.start(reader, session, book, given.start)
    stopped = given.start + given.timer * MINUTE
    _ = await reading.stop(reader, session, stopped)
    if given.summary is None:
        _ = await reading.complete_without_summary(reader, session, stopped)
    else:
        _ = await reading.submit_summary(reader, session, given.summary, stopped)
    if given.complete:
        assert await reading.pages_complete(reader, session, "en") is None


async def photograph(
    reading: ReadingUseCases, nth: int, words: int, *, number: int | None = 12, photo: int = 1
) -> None:
    page_reader = reading.page_reader
    assert isinstance(page_reader, ScriptedPageReader)
    # Short words, so a long page stays within its bound. Two photos of a session differ.
    content = " ".join([("ox", "ax")[photo - 1]] * words)
    page = ReadPage(number=number, text=content, framing="whole", legibility="clear")
    page_reader.answer = ReadPages(pages=[page], model="a-model")
    scan = ScanId(UUID(int=session_id(nth).int * 1000 + photo))
    _ = await reading.scan(READER, session_id(nth), scan, PHOTO, at(14, 12))


async def viewed(
    reading: ReadingUseCases, nth: int, reader: AccountId = READER
) -> ReadingSessionView:
    found = await reading.get(reader, session_id(nth))
    assert isinstance(found, ReadingSessionView)
    assert found.quiz is not None
    return found


async def scored(reading: ReadingUseCases, nth: int, reader: AccountId = READER) -> Score | None:
    quiz = (await viewed(reading, nth, reader)).quiz
    assert quiz is not None
    return quiz.score


async def parts(reading: ReadingUseCases, nth: int) -> tuple[Part, ...]:
    found = await scored(reading, nth)
    assert found is not None
    return tuple(found.parts)


def forget_day(database: MemoryDatabase, nth: int) -> None:
    """Make the reading session one that was stored before days were kept."""
    sessions = database.state.sessions
    sessions[session_id(nth)] = replace(sessions[session_id(nth)], day=None)


@pytest.mark.requirement("SES-015")
async def test_the_day_is_that_of_the_offset_of_the_start(
    reading: ReadingUseCases, books: BookUseCases, database: MemoryDatabase
) -> None:
    book = await add_book(books)

    _ = await reading.start(READER, session_id(1), book, at(14, 23, offset=-5))

    assert database.state.sessions[session_id(1)].day == date(2026, 3, 14)


@pytest.mark.requirement("SES-015")
async def test_a_repeated_start_with_another_offset_keeps_the_day(
    reading: ReadingUseCases, books: BookUseCases, database: MemoryDatabase
) -> None:
    book = await add_book(books)
    first = at(14, 23, offset=-5)

    _ = await reading.start(READER, session_id(1), book, first)
    again = await reading.start(READER, session_id(1), book, first.astimezone(UTC))

    assert isinstance(again, ReadingSessionView)
    assert database.state.sessions[session_id(1)].day == date(2026, 3, 14)


@pytest.mark.requirement("SCORE-003")
@pytest.mark.parametrize(
    ("timers", "expected"),
    [
        ((20, 20), (Part("reading", 40), Part("reading", 20, limited=True))),
        ((30, 10), (Part("reading", 60), Part("reading", 0, limited=True))),
    ],
)
async def test_two_reading_sessions_of_one_day_share_the_limit_also_of_two_books(
    reading: ReadingUseCases,
    books: BookUseCases,
    timers: tuple[int, int],
    expected: tuple[Part, Part],
) -> None:
    one, other = await add_book(books), await add_book(books)
    first, second = timers

    await read(reading, one, Read(1, at(14, 10), timer=first))
    await read(reading, other, Read(2, at(14, 12), timer=second))

    earlier, later = expected
    assert (await parts(reading, 1), await parts(reading, 2)) == ((earlier,), (later,))


@pytest.mark.requirement("SCORE-003")
async def test_the_next_day_starts_again(reading: ReadingUseCases, books: BookUseCases) -> None:
    book = await add_book(books)

    await read(reading, book, Read(1, at(14, 10), timer=30))
    await read(reading, book, Read(2, at(15, 10), timer=30))

    assert await parts(reading, 2) == (Part("reading", 60), Part("streak", 5))


@pytest.mark.requirement("SCORE-003")
async def test_two_reading_sessions_of_one_utc_date_with_two_days_share_no_limit(
    reading: ReadingUseCases, books: BookUseCases
) -> None:
    book = await add_book(books)

    # 14:00 on the 14th in UTC, which is the 15th twelve hours ahead.
    await read(reading, book, Read(1, at(14, 10), timer=30))
    await read(reading, book, Read(2, at(15, 2, offset=12), timer=30))

    assert await parts(reading, 2) == (Part("reading", 60), Part("streak", 5))


@pytest.mark.requirement("SCORE-003")
@pytest.mark.requirement("SCORE-006")
async def test_another_reader_and_a_reading_session_without_a_day_count_in_no_limit(
    reading: ReadingUseCases, books: BookUseCases, database: MemoryDatabase
) -> None:
    book = await add_book(books)
    database.link(book, OTHER_READER)

    await read(reading, book, Read(1, at(14, 8), timer=30, reader=OTHER_READER))
    await read(reading, book, Read(2, at(14, 9), timer=30))
    forget_day(database, 2)
    await read(reading, book, Read(3, at(14, 10), timer=30))

    assert await scored(reading, 2) is None
    assert await parts(reading, 3) == (Part("reading", 60),)


@pytest.mark.requirement("SCORE-003")
async def test_an_equal_start_is_ordered_by_the_identifier(
    reading: ReadingUseCases, books: BookUseCases
) -> None:
    book = await add_book(books)

    await read(reading, book, Read(2, at(14, 10)))
    await read(reading, book, Read(1, at(14, 10)))

    assert await parts(reading, 1) == (Part("reading", 40),)
    assert await parts(reading, 2) == (Part("reading", 20, limited=True),)


@pytest.mark.requirement("SCORE-003")
async def test_a_stated_reading_time_counts_in_the_limit(
    reading: ReadingUseCases, books: BookUseCases
) -> None:
    book = await add_book(books)
    await read(reading, book, Read(1, at(14, 10), timer=30))
    await read(reading, book, Read(2, at(14, 12), timer=30))

    _ = await reading.state_reading_time(READER, session_id(1), 10)

    assert await parts(reading, 1) == (Part("reading", 20),)
    assert await parts(reading, 2) == (Part("reading", 40, limited=True),)


@pytest.mark.requirement("SCORE-003")
@pytest.mark.parametrize("timer", [5, 20, 30])
async def test_a_reading_session_that_arrives_late_does_not_lower_the_sum_of_the_day(
    reading: ReadingUseCases,
    books: BookUseCases,
    rewards: RewardUseCases,
    database: MemoryDatabase,
    timer: int,
) -> None:
    book = await add_book(books)
    await read(reading, book, Read(1, at(14, 12)))
    before = await rewards.balance(await account(database))

    await read(reading, book, Read(2, at(14, 10), timer=timer))

    assert await rewards.balance(await account(database)) == min(60, before + 2 * timer)


@pytest.mark.requirement("SCORE-003")
@pytest.mark.requirement("SPEED-002")
async def test_an_earlier_reading_session_whose_photos_come_takes_room_from_a_later_one(
    reading: ReadingUseCases,
    books: BookUseCases,
    rewards: RewardUseCases,
    database: MemoryDatabase,
) -> None:
    await set_age(database, EIGHT)
    book = await add_book(books)
    await read(reading, book, Read(1, at(14, 10), timer=30, complete=False))
    await read(reading, book, Read(2, at(14, 12)))
    waiting = (await parts(reading, 1), await parts(reading, 2))
    before = await rewards.balance(await account(database))

    await photograph(reading, 1, 2000)

    assert waiting == ((), (Part("reading", 40),))
    assert await parts(reading, 1) == (Part("reading", 60),)
    assert await parts(reading, 2) == (Part("reading", 0, limited=True),)
    assert (before, await rewards.balance(await account(database))) == (40, 60)


@pytest.mark.requirement("SCORE-002")
@pytest.mark.parametrize("born", [EIGHT, date(2016, 1, 1), None])
async def test_every_tier_earns_the_same(
    reading: ReadingUseCases, books: BookUseCases, database: MemoryDatabase, born: date | None
) -> None:
    await set_age(database, born)

    await read(reading, await add_book(books), Read(1, at(14, 10), summary="A fox waits."))

    assert await parts(reading, 1) == (Part("reading", 40), Part("summary", 15))


@pytest.mark.requirement("SCORE-005")
@pytest.mark.usefixtures("with_readers")
async def test_without_a_reading_session_the_balance_is_zero(
    rewards: RewardUseCases, database: MemoryDatabase
) -> None:
    assert await rewards.balance(await account(database)) == 0


@pytest.mark.requirement("SCORE-006")
async def test_reading_sessions_without_a_day_add_nothing_to_the_balance(
    reading: ReadingUseCases,
    books: BookUseCases,
    rewards: RewardUseCases,
    database: MemoryDatabase,
) -> None:
    book = await add_book(books)
    await read(reading, book, Read(1, at(14, 10), summary="A fox waits."))
    forget_day(database, 1)
    none = await rewards.balance(await account(database))

    await read(reading, book, Read(2, at(15, 10)))

    assert (none, await rewards.balance(await account(database))) == (0, 40)


@pytest.mark.requirement("SCORE-005")
async def test_the_balance_is_the_sum_over_the_days_and_books(
    reading: ReadingUseCases,
    books: BookUseCases,
    rewards: RewardUseCases,
    database: MemoryDatabase,
) -> None:
    one, other = await add_book(books), await add_book(books)
    await read(reading, one, Read(1, at(14, 10), summary="A fox waits."))
    await read(reading, other, Read(2, at(15, 10), timer=10))

    assert await rewards.balance(await account(database)) == 55 + 20


@pytest.mark.requirement("SCORE-005")
async def test_a_corrected_or_deleted_fact_lowers_the_balance(
    reading: ReadingUseCases,
    books: BookUseCases,
    rewards: RewardUseCases,
    database: MemoryDatabase,
) -> None:
    one, other = await add_book(books), await add_book(books)
    await read(reading, one, Read(1, at(14, 10)))
    await read(reading, other, Read(2, at(15, 10)))

    _ = await reading.state_reading_time(READER, session_id(1), 5)
    stated = await rewards.balance(await account(database))
    assert await books.delete(await account(database), other) is None

    assert (stated, await rewards.balance(await account(database))) == (50, 10)


@pytest.mark.requirement("SCORE-005")
@pytest.mark.requirement("SPEED-003")
async def test_a_photo_that_comes_later_shows_that_a_timer_ran_on(
    reading: ReadingUseCases, books: BookUseCases
) -> None:
    await read(reading, await add_book(books), Read(1, at(14, 10), timer=45))
    alone = (await viewed(reading, 1)).quiz

    await photograph(reading, 1, 250)
    photographed = (await viewed(reading, 1)).quiz
    _ = await reading.state_reading_time(READER, session_id(1), 30)

    assert alone is not None
    assert photographed is not None
    assert alone.reading_time is not None
    assert photographed.reading_time is not None
    assert (alone.reading_time.asked, photographed.reading_time.asked) == (False, True)
    assert alone.score == Score((Part("reading", 60, limited=True),))
    assert photographed.score == Score((Part("reading", 4),))
    assert await parts(reading, 1) == (Part("reading", 60),)


@pytest.mark.requirement("SCORE-005")
@pytest.mark.requirement("SPEED-003")
async def test_reading_sessions_that_arrive_late_can_show_that_a_timer_ran_on(
    reading: ReadingUseCases, books: BookUseCases
) -> None:
    book = await add_book(books)
    await read(reading, book, Read(1, at(14, 10), timer=25))
    await photograph(reading, 1, 1650)
    before = await parts(reading, 1)

    for nth in (2, 3, 4):
        await read(reading, book, Read(nth, at(10, nth), timer=1))
        await photograph(reading, nth, 165)

    assert (before, await parts(reading, 1)) == ((Part("reading", 50),), (Part("reading", 20),))


@pytest.mark.requirement("SCORE-005")
async def test_the_balance_is_the_sum_of_the_scores_read_one_at_a_time(
    reading: ReadingUseCases,
    books: BookUseCases,
    assessment: AssessmentUseCases,
    rewards: RewardUseCases,
    database: MemoryDatabase,
) -> None:
    book = await add_book(books)
    count = 16
    for nth in range(1, count + 1):
        # Two on each day. Every fifth one still waits for photos.
        given = Read(
            nth,
            at(1 + nth // 2, 8 + nth % 2 * 4),
            timer=15 + nth,
            summary="A fox waits." if nth % 3 else None,
            complete=nth % 5 != 0,
        )
        await read(reading, book, given)
        # Pages without a number, so the page break between them is checked.
        await photograph(reading, nth, 120 + nth, number=None, photo=1)
        await photograph(reading, nth, 110, number=None, photo=2)
        if given.complete:
            assert await assessment.assess_next()
    for nth in (4, 9):
        _ = await reading.state_reading_time(READER, session_id(nth), 7)
    for nth in (2, 7):
        forget_day(database, nth)
    for nth in (1, 8):
        quiz = (await viewed(reading, nth)).quiz
        assert quiz is not None
        for state in quiz.questions:
            _ = await reading.answer(READER, session_id(nth), state.question.id, 0)

    singles = [await scored(reading, nth) for nth in range(1, count + 1)]

    assert database.state.page_breaks
    assert [each is None for each in singles].count(True) == 2
    assert await rewards.balance(await account(database)) == sum(
        each.points for each in singles if each is not None
    )
