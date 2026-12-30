"""The reading time of a handed-in reading session, and the points that follow from it."""

from datetime import UTC, date, datetime, timedelta
from uuid import UUID

import pytest

from dogear_adapters.fakes import MemoryDatabase, ScriptedPageBreakChecker, ScriptedPageReader
from dogear_application.books import BookUseCases
from dogear_application.ports import CheckedBreak, ReadPages
from dogear_application.quiz import QuizView
from dogear_application.reading import ReadingSessionView, ReadingUseCases
from dogear_derived.speed import ReadingTime
from dogear_domain.accounts import BirthDate, Tier
from dogear_domain.books import Book
from dogear_domain.identifiers import AccountId, BookId, ReadingSessionId, ScanId
from dogear_domain.reading import ReadPage
from dogear_domain.rejection import Rejected

READER = AccountId(UUID(int=101))
OTHER_READER = AccountId(UUID(int=102))
START = datetime(2026, 3, 1, 16, 0, tzinfo=UTC)
DAY = timedelta(days=1)
MINUTE = timedelta(minutes=1)
PHOTO = b"\xff\xd8\xff\xe0 a page"
# Eight years old at each reading session here: 100 words a minute.
BORN = date(2018, 1, 1)


def session_id(nth: int) -> ReadingSessionId:
    return ReadingSessionId(UUID(int=200 + nth))


def text(words: int) -> str:
    return " ".join(["fox"] * words)


@pytest.fixture(autouse=True)
async def reader_of_eight(with_readers: MemoryDatabase) -> None:
    async with with_readers.begin() as work:
        await work.accounts.set_tier(READER, BirthDate(BORN), None)


async def add_book(books: BookUseCases, language: str = "en") -> BookId:
    book = await books.add(READER, "The Fox and the Crow", language, 48)
    assert isinstance(book, Book)
    return book.id


async def send_photo(
    reading: ReadingUseCases, nth: int, photo: int, number: int | None, content: str
) -> None:
    page_reader = reading.page_reader
    assert isinstance(page_reader, ScriptedPageReader)
    page = ReadPage(number=number, text=content, framing="whole", legibility="clear")
    page_reader.answer = ReadPages(pages=[page], model="a-model")
    scan = ScanId(UUID(int=session_id(nth).int * 1000 + photo))
    _ = await reading.scan(READER, session_id(nth), scan, PHOTO, START)


async def photograph(reading: ReadingUseCases, nth: int, number: int, words: int) -> None:
    """A photo of the page with this number."""
    await send_photo(reading, nth, number, number, text(words))


async def hand_in(
    reading: ReadingUseCases,
    book: BookId,
    *,
    nth: int = 1,
    timer: int = 100,
    pages: tuple[tuple[int, int], ...] = ((12, 2000),),
) -> None:
    """A complete reading session of day `nth`, with a photo of each page as number and words."""
    await hand_in_early(reading, book, nth=nth, timer=timer)
    for number, words in pages:
        await photograph(reading, nth, number, words)
    assert await reading.pages_complete(READER, session_id(nth), "nl") is None


async def hand_in_early(
    reading: ReadingUseCases, book: BookId, *, nth: int = 1, timer: int = 100
) -> None:
    """A handed-in reading session of day `nth` whose photos can still come."""
    started = START + nth * DAY
    stopped = started + timer * MINUTE
    _ = await reading.start(READER, session_id(nth), book, started)
    _ = await reading.stop(READER, session_id(nth), stopped)
    _ = await reading.complete_without_summary(READER, session_id(nth), stopped)


async def view(reading: ReadingUseCases, nth: int = 1) -> QuizView:
    found = await reading.get(READER, session_id(nth))
    assert isinstance(found, ReadingSessionView)
    assert found.quiz is not None
    return found.quiz


async def told(reading: ReadingUseCases, nth: int = 1) -> tuple[int, ReadingTime | None]:
    found = await view(reading, nth)
    assert found.score is not None
    return found.score.points, found.reading_time


def counted(minutes: int, *, asked: bool) -> ReadingTime:
    return ReadingTime(minutes * MINUTE, asked=asked)


@pytest.mark.requirement("SCORE-002")
@pytest.mark.requirement("SPEED-003")
async def test_the_points_of_a_timer_that_ran_on_are_those_of_the_likely_time(
    reading: ReadingUseCases, books: BookUseCases
) -> None:
    await hand_in(reading, await add_book(books))

    assert await told(reading) == (40, counted(20, asked=True))


@pytest.mark.requirement("TIER-001")
@pytest.mark.requirement("SPEED-003")
@pytest.mark.parametrize("given", [None, "starter", "explorer", "navigator"])
async def test_a_given_tier_changes_no_usual_reading_speed(
    reading: ReadingUseCases, books: BookUseCases, database: MemoryDatabase, given: Tier | None
) -> None:
    async with database.begin() as work:
        await work.accounts.set_tier(READER, BirthDate(BORN), given)

    await hand_in(reading, await add_book(books))

    assert await told(reading) == (40, counted(20, asked=True))


@pytest.mark.requirement("SCORE-002")
@pytest.mark.requirement("SES-010")
@pytest.mark.parametrize(("minutes", "points"), [(100, 60), (20, 40), (30, 60), (1, 2)])
async def test_the_points_follow_the_time_that_the_reader_states(
    reading: ReadingUseCases, books: BookUseCases, minutes: int, points: int
) -> None:
    await hand_in(reading, await add_book(books))

    answered = await reading.state_reading_time(READER, session_id(1), minutes)

    assert isinstance(answered, ReadingSessionView)
    assert answered.quiz is not None
    assert answered.quiz.score is not None
    assert (answered.quiz.score.points, answered.quiz.reading_time) == (
        points,
        counted(minutes, asked=False),
    )
    assert await told(reading) == (points, counted(minutes, asked=False))


@pytest.mark.requirement("SES-010")
async def test_a_later_stated_time_replaces_the_earlier_one(
    reading: ReadingUseCases, books: BookUseCases
) -> None:
    await hand_in(reading, await add_book(books))

    _ = await reading.state_reading_time(READER, session_id(1), 30)
    _ = await reading.state_reading_time(READER, session_id(1), 100)

    assert await told(reading) == (60, counted(100, asked=False))


@pytest.mark.requirement("SES-010")
async def test_a_time_longer_than_the_timer_is_refused_and_not_stored(
    reading: ReadingUseCases, books: BookUseCases, database: MemoryDatabase
) -> None:
    await hand_in(reading, await add_book(books))

    refused = await reading.state_reading_time(READER, session_id(1), 101)

    assert refused == Rejected("reading_time_too_long")
    assert not database.state.reading_times


@pytest.mark.requirement("SES-010")
async def test_an_unfinished_reading_session_takes_no_time(
    reading: ReadingUseCases, books: BookUseCases
) -> None:
    _ = await reading.start(READER, session_id(1), await add_book(books), START)
    _ = await reading.stop(READER, session_id(1), START + 20 * MINUTE)

    refused = await reading.state_reading_time(READER, session_id(1), 10)

    assert refused == Rejected("reading_session_not_completed")


@pytest.mark.requirement("SES-004")
async def test_another_account_states_no_time(
    reading: ReadingUseCases, books: BookUseCases
) -> None:
    await hand_in(reading, await add_book(books))

    refused = await reading.state_reading_time(OTHER_READER, session_id(1), 10)

    assert refused == Rejected("reading_session_unknown")


@pytest.mark.requirement("SCORE-002")
async def test_the_points_of_a_reading_session_never_go_down_while_its_photos_come_in(
    reading: ReadingUseCases, books: BookUseCases
) -> None:
    await hand_in_early(reading, await add_book(books))
    before = await told(reading)
    # A page with a picture has no words.
    await photograph(reading, 1, 11, 0)
    picture = await told(reading)
    await photograph(reading, 1, 12, 500)
    some = await told(reading)
    await photograph(reading, 1, 13, 1500)
    every = await told(reading)
    assert await reading.pages_complete(READER, session_id(1), "nl") is None

    assert [before, picture, some, every] == [(0, None), (0, None), (10, None), (40, None)]
    assert await told(reading) == (40, counted(20, asked=True))


@pytest.mark.requirement("SCORE-002")
async def test_the_points_never_go_down_while_a_page_between_two_others_is_still_to_come(
    reading: ReadingUseCases, books: BookUseCases
) -> None:
    await hand_in_early(reading, await add_book(books))
    await photograph(reading, 1, 12, 1600)
    first = await told(reading)
    await photograph(reading, 1, 14, 1600)
    gap = await told(reading)
    await photograph(reading, 1, 13, 0)
    every = await told(reading)

    # 16 minutes of words, then 32. Counting a missing page would have given 48, and all 100.
    assert [points for points, _ in (first, gap, every)] == [32, 60, 60]


@pytest.mark.requirement("SES-010")
async def test_a_stated_time_is_told_while_photos_can_still_come(
    reading: ReadingUseCases, books: BookUseCases
) -> None:
    await hand_in_early(reading, await add_book(books))

    _ = await reading.state_reading_time(READER, session_id(1), 12)

    assert await told(reading) == (24, counted(12, asked=False))


@pytest.mark.requirement("SPEED-002")
async def test_a_missing_page_of_a_book_without_numbers_counts(
    reading: ReadingUseCases, books: BookUseCases, page_break_checker: ScriptedPageBreakChecker
) -> None:
    # The text does not run on from the first photo to the second, so a page is missing between.
    first, second = text(1000), " ".join(["crow"] * 1000)
    does_not = CheckedBreak("does_not", "a-checker", "page-break-1")
    page_break_checker.answers = {(first, second): does_not, (second, first): does_not}
    await hand_in_early(reading, await add_book(books), timer=121)
    await send_photo(reading, 1, 1, None, first)
    await send_photo(reading, 1, 2, None, second)
    assert await reading.pages_complete(READER, session_id(1), "nl") is None

    assert await told(reading) == (60, counted(30, asked=True))


@pytest.mark.requirement("SPEED-001")
async def test_the_own_speed_counts_the_pages_named_as_missing(
    reading: ReadingUseCases, books: BookUseCases
) -> None:
    book = await add_book(books)
    for nth in (1, 2, 3):
        # Two of four pages photographed: 2000 words in 20 minutes, so 100 words a minute.
        await hand_in(reading, book, nth=nth, timer=20, pages=((12, 500), (15, 500)))

    await hand_in(reading, book, nth=4, timer=75)

    # 40 for the time, and 5 for a day in a streak.
    assert await told(reading, 4) == (45, counted(20, asked=True))


@pytest.mark.requirement("SPEED-003")
async def test_the_timer_counts_where_the_pages_hold_no_words(
    reading: ReadingUseCases, books: BookUseCases
) -> None:
    await hand_in(reading, await add_book(books), pages=((12, 0),))

    assert await told(reading) == (60, counted(100, asked=False))


@pytest.mark.requirement("SPEED-003")
async def test_without_photos_nobody_is_asked(
    reading: ReadingUseCases, books: BookUseCases
) -> None:
    await hand_in(reading, await add_book(books), pages=())

    assert await told(reading) == (60, counted(100, asked=False))


@pytest.mark.requirement("SPEED-002")
async def test_a_missing_page_counts_with_the_words_of_a_page(
    reading: ReadingUseCases, books: BookUseCases
) -> None:
    # Two pages are missing: 4000 words in all, so 40 minutes, and the timer is over 3 times that.
    book = await add_book(books)
    await hand_in(reading, book, timer=121, pages=((12, 1000), (15, 1000)))

    assert await told(reading) == (60, counted(40, asked=True))


@pytest.mark.requirement("SPEED-001")
async def test_after_three_reading_sessions_the_reader_is_judged_by_their_own_speed(
    reading: ReadingUseCases, books: BookUseCases
) -> None:
    book = await add_book(books)
    for nth in (1, 2, 3):
        # 50 words a minute.
        await hand_in(reading, book, nth=nth, timer=40)

    # The likely time is 40 minutes, and the timer is more than twice that.
    await hand_in(reading, book, nth=4, timer=81)
    await hand_in(reading, await add_book(books, "nl"), nth=5, timer=60)

    # 60 for the time, and 5 for a day in a streak.
    assert await told(reading, 4) == (65, counted(40, asked=True))
    # In another language the speed for the age holds: 60 minutes are 3 times 20, no more.
    assert await told(reading, 5) == (65, counted(60, asked=False))
