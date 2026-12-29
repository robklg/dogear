"""The book progress of an account, its finished books and its statistics over time."""

from collections.abc import Sequence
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
from dogear_application.statistics import SessionOverTime, StatisticsUseCases
from dogear_derived.statistics import Statistic
from dogear_domain.accounts import Account, AccountName, BirthDate, Role
from dogear_domain.books import Book
from dogear_domain.identifiers import AccountId, BookId, ReadingSessionId, ScanId
from dogear_domain.reading import ReadPage
from dogear_domain.rejection import Rejected
from dogear_domain.skills import Skill

READER = AccountId(UUID(int=101))
OTHER_READER = AccountId(UUID(int=102))
START = datetime(2026, 3, 1, 16, 0, tzinfo=UTC)
PHOTO = b"\xff\xd8\xff\xe0 a page"


def account(reader: AccountId, *, born: date | None = None, role: Role = "reader") -> Account:
    return Account(
        id=reader,
        name=AccountName("Bookworm"),
        role=role,
        birth_date=None if born is None else BirthDate(born),
    )


@pytest.fixture
def statistics(database: MemoryDatabase) -> StatisticsUseCases:
    return StatisticsUseCases(database=database)


async def added(books: BookUseCases, database: MemoryDatabase, title: str) -> BookId:
    book = await books.add(READER, title, "en", 148)
    assert isinstance(book, Book)
    database.link(book.id, OTHER_READER)
    return book.id


@pytest.fixture
async def book(books: BookUseCases, database: MemoryDatabase) -> BookId:
    return await added(books, database, "The Fox and the Crow")


def session_id(nth: int) -> ReadingSessionId:
    return ReadingSessionId(UUID(int=200 + nth))


async def read(
    reading: ReadingUseCases,
    book: BookId,
    nth: int,
    *photos: tuple[int, ...],
    reader: AccountId = READER,
    hand_in: bool = True,
) -> None:
    """Reading session `nth`, of 20 minutes on day `nth`, with a photo of each group of pages."""
    at = START + timedelta(days=nth)
    _ = await reading.start(reader, session_id(nth), book, at)
    _ = await reading.stop(reader, session_id(nth), at + timedelta(minutes=20))
    page_reader = reading.page_reader
    assert isinstance(page_reader, ScriptedPageReader)
    for index, numbers in enumerate(photos):
        pages = [
            ReadPage(number=number, text="one two three", framing="whole", legibility="clear")
            for number in numbers
        ]
        page_reader.answer = ReadPages(pages=pages, model="a-model")
        scan = ScanId(UUID(int=1000 * nth + index))
        _ = await reading.scan(reader, session_id(nth), scan, PHOTO, at)
    if hand_in:
        _ = await reading.complete_without_summary(reader, session_id(nth), at + timedelta(hours=1))
        # Until the device tells that the pages are complete, the score counts no time.
        assert await reading.pages_complete(reader, session_id(nth), "en") is None


async def progress(
    statistics: StatisticsUseCases, principal: Account, book: BookId
) -> dict[str, int]:
    found = await statistics.book_progress(principal, book)
    assert not isinstance(found, Rejected)
    return {each.key: each.value for each in found}


@pytest.mark.requirement("SES-011")
async def test_a_book_that_was_not_read_has_zeros_and_no_score(
    reading: ReadingUseCases, statistics: StatisticsUseCases, book: BookId
) -> None:
    await read(reading, book, 1, hand_in=False)

    assert await statistics.book_progress(account(READER), book) == [
        Statistic("reading_sessions", 0),
        Statistic("reading_minutes", 0),
        Statistic("pages", 0),
    ]


@pytest.mark.requirement("SES-011")
async def test_only_the_handed_in_reading_sessions_of_the_reader_and_the_book_count(
    reading: ReadingUseCases,
    statistics: StatisticsUseCases,
    books: BookUseCases,
    database: MemoryDatabase,
    book: BookId,
) -> None:
    other = await added(books, database, "The Crow")
    await read(reading, book, 1)
    await read(reading, book, 2, hand_in=False)
    await read(reading, other, 3)
    await read(reading, book, 4, reader=OTHER_READER)

    found = await progress(statistics, account(READER), book)

    assert (found["reading_sessions"], found["reading_minutes"]) == (1, 20)


@pytest.mark.requirement("SES-011")
async def test_a_finished_book_starts_at_zero(
    reading: ReadingUseCases, statistics: StatisticsUseCases, book: BookId
) -> None:
    await read(reading, book, 1, (11,))
    assert await reading.finish_book(READER, book, START + timedelta(days=2)) is None

    assert (await progress(statistics, account(READER), book))["reading_sessions"] == 0

    await read(reading, book, 3)

    assert (await progress(statistics, account(READER), book))["reading_sessions"] == 1


@pytest.mark.requirement("SES-011")
async def test_a_stated_reading_time_counts_in_place_of_the_timer(
    reading: ReadingUseCases, statistics: StatisticsUseCases, book: BookId
) -> None:
    await read(reading, book, 1)
    _ = await reading.state_reading_time(READER, session_id(1), 7)

    assert (await progress(statistics, account(READER), book))["reading_minutes"] == 7


@pytest.mark.requirement("SES-011")
async def test_a_page_on_two_photos_counts_once(
    reading: ReadingUseCases, statistics: StatisticsUseCases, book: BookId
) -> None:
    await read(reading, book, 1, (11, 12), (12,))

    assert (await progress(statistics, account(READER), book))["pages"] == 2


@pytest.mark.requirement("SES-011")
async def test_a_page_that_two_reading_sessions_share_counts_once(
    reading: ReadingUseCases, statistics: StatisticsUseCases, book: BookId
) -> None:
    await read(reading, book, 1, (11, 12))
    await read(reading, book, 2, (12, 13))

    assert (await progress(statistics, account(READER), book))["pages"] == 3


@pytest.mark.requirement("SES-011")
async def test_the_book_progress_is_the_sum_of_its_reading_sessions(
    reading: ReadingUseCases, statistics: StatisticsUseCases, book: BookId
) -> None:
    await read(reading, book, 1, (11,))
    one = await progress(statistics, account(READER), book)
    assert await reading.finish_book(READER, book, START + timedelta(days=2)) is None
    await read(reading, book, 3, (12, 13))
    two = await progress(statistics, account(READER), book)
    # Without the finish both count.
    reading_database = reading.database
    assert isinstance(reading_database, MemoryDatabase)
    reading_database.state.finished.clear()

    both = await progress(statistics, account(READER), book)

    summed = {key: one[key] + two[key] for key in one if key != "average_pages"}
    assert {key: value for key, value in both.items() if key != "average_pages"} == summed


@pytest.mark.requirement("SES-016")
async def test_a_second_finish_counts_the_second_reading_only(
    reading: ReadingUseCases, statistics: StatisticsUseCases, book: BookId
) -> None:
    await read(reading, book, 1, (11, 12, 13))
    await read(reading, book, 2, (14, 15, 16))
    assert await reading.finish_book(READER, book, START + timedelta(days=3)) is None
    ((_, first),) = await finished_books(statistics, account(READER))
    await read(reading, book, 4, (17,))
    again = await progress(statistics, account(READER), book)
    assert await reading.finish_book(READER, book, START + timedelta(days=5)) is None

    ((_, second),) = await finished_books(statistics, account(READER))

    assert (first["days_read"], first["average_pages"]) == (2, 3)
    assert (second["days_read"], second["average_pages"]) == (1, 1)
    # The points are those of the second reading alone.
    assert second["points"] == again["points"] < first["points"]


@pytest.mark.requirement("SES-016")
async def test_a_finish_adds_nothing_to_the_balance(
    reading: ReadingUseCases, database: MemoryDatabase, book: BookId
) -> None:
    await read(reading, book, 1)
    rewards = RewardUseCases(database)
    before = await rewards.balance(account(READER))

    assert await reading.finish_book(READER, book, START + timedelta(days=2)) is None

    assert await rewards.balance(account(READER)) == before


@pytest.mark.requirement("SCORE-002")
@pytest.mark.parametrize("born", [date(2018, 1, 1), None], ids=["eight", "no birth date"])
async def test_the_points_are_a_statistic_in_every_tier(
    reading: ReadingUseCases,
    statistics: StatisticsUseCases,
    book: BookId,
    born: date | None,
) -> None:
    await read(reading, book, 1)

    found = await progress(statistics, account(READER, born=born), book)

    assert set(found) == {"reading_sessions", "reading_minutes", "pages", "points", "days_read"}
    assert found["points"] == 40


@pytest.mark.requirement("SCORE-006")
async def test_a_reading_session_without_a_day_adds_no_points(
    reading: ReadingUseCases,
    statistics: StatisticsUseCases,
    book: BookId,
    database: MemoryDatabase,
) -> None:
    await read(reading, book, 1)
    session = database.state.sessions[session_id(1)]
    database.state.sessions[session_id(1)] = replace(session, day=None)

    found = await progress(statistics, account(READER), book)

    assert set(found) == {"reading_sessions", "reading_minutes", "pages", "days_read"}


@pytest.mark.requirement("BOOK-016")
async def test_a_reader_gets_no_book_progress_of_a_book_of_another(
    statistics: StatisticsUseCases, books: BookUseCases
) -> None:
    theirs = await books.add(OTHER_READER, "The Crow", "en", None)
    assert isinstance(theirs, Book)

    found = await statistics.book_progress(account(READER), theirs.id)

    assert found == Rejected("book_unknown")


async def finished_books(
    statistics: StatisticsUseCases, principal: Account
) -> list[tuple[BookId, dict[str, int]]]:
    return [
        (found.book, {each.key: each.value for each in found.statistics})
        for found in await statistics.finished_books(principal)
    ]


@pytest.mark.requirement("SES-013")
async def test_a_finished_book_has_the_sums_of_its_reading_sessions(
    reading: ReadingUseCases, statistics: StatisticsUseCases, book: BookId
) -> None:
    await read(reading, book, 1, (11, 12))
    await read(reading, book, 2, (12, 13))
    before = await progress(statistics, account(READER), book)
    finished_at = START + timedelta(days=3)
    assert await reading.finish_book(READER, book, finished_at) is None

    (found,) = await statistics.finished_books(account(READER))

    assert (found.book, found.finished_at) == (book, finished_at)
    values = {each.key: each.value for each in found.statistics}
    assert values == before
    assert (values["reading_sessions"], values["pages"]) == (2, 3)


@pytest.mark.requirement("SES-013")
async def test_a_stated_reading_time_counts_for_a_finished_book(
    reading: ReadingUseCases, statistics: StatisticsUseCases, book: BookId
) -> None:
    await read(reading, book, 1)
    _ = await reading.state_reading_time(READER, session_id(1), 7)
    assert await reading.finish_book(READER, book, START + timedelta(days=2)) is None

    ((_, values),) = await finished_books(statistics, account(READER))

    assert values["reading_minutes"] == 7


@pytest.mark.requirement("SES-013")
async def test_a_finished_book_without_a_reading_session_has_no_statistics(
    reading: ReadingUseCases, statistics: StatisticsUseCases, book: BookId
) -> None:
    assert await reading.finish_book(READER, book, START) is None

    assert await finished_books(statistics, account(READER)) == [(book, {})]


@pytest.mark.requirement("SES-012")
async def test_a_book_that_is_handed_in_again_after_its_finish_is_not_listed(
    reading: ReadingUseCases, statistics: StatisticsUseCases, book: BookId
) -> None:
    await read(reading, book, 1)
    assert await reading.finish_book(READER, book, START + timedelta(days=2)) is None
    await read(reading, book, 3)

    assert await finished_books(statistics, account(READER)) == []


@pytest.mark.requirement("SES-012", "SES-013")
@pytest.mark.parametrize("role", ["reader", "parent"])
async def test_the_finishes_and_reading_sessions_of_another_reader_do_not_count(
    reading: ReadingUseCases, statistics: StatisticsUseCases, book: BookId, role: Role
) -> None:
    await read(reading, book, 1, reader=OTHER_READER)
    assert await reading.finish_book(OTHER_READER, book, START + timedelta(days=2)) is None

    assert await finished_books(statistics, account(READER, role=role)) == []

    assert await reading.finish_book(READER, book, START + timedelta(days=2)) is None
    assert await finished_books(statistics, account(READER, role=role)) == [(book, {})]


@pytest.mark.requirement("SES-012")
async def test_a_deleted_book_is_not_listed(
    reading: ReadingUseCases,
    statistics: StatisticsUseCases,
    books: BookUseCases,
    book: BookId,
) -> None:
    await read(reading, book, 1)
    assert await reading.finish_book(READER, book, START + timedelta(days=2)) is None
    assert await books.delete(account(READER), book) is None

    assert await finished_books(statistics, account(READER)) == []


@pytest.mark.requirement("BOOK-016", "SES-011")
async def test_a_parent_gets_no_book_progress_of_a_book_of_another(
    reading: ReadingUseCases, statistics: StatisticsUseCases, books: BookUseCases
) -> None:
    theirs = await books.add(OTHER_READER, "The Crow", "en", None)
    assert isinstance(theirs, Book)
    await read(reading, theirs.id, 1, reader=OTHER_READER)

    found = await statistics.book_progress(account(READER, role="parent"), theirs.id)

    assert found == Rejected("book_unknown")


def day_of(nth: int) -> date:
    """The day of reading session `nth`."""
    return (START + timedelta(days=nth)).date()


@dataclass(frozen=True, slots=True)
class Passage:
    """What is photographed of a reading session, and what it asks."""

    # The words of each page.
    words: int = 2000
    pages: tuple[int, ...] = (12,)
    # With the goal comprehension the reader gets inferential questions.
    goals: tuple[Skill, ...] = ("comprehension",)
    at: datetime | None = None


async def read_passage(
    reading: ReadingUseCases, book: BookId, nth: int, passage: Passage | None = None
) -> None:
    """Reading session `nth`, of 20 minutes, with a photo of each page."""
    given = Passage() if passage is None else passage
    start = START + timedelta(days=nth) if given.at is None else given.at
    _ = await reading.start(READER, session_id(nth), book, start, given.goals)
    _ = await reading.stop(READER, session_id(nth), start + timedelta(minutes=20))
    page_reader = reading.page_reader
    assert isinstance(page_reader, ScriptedPageReader)
    for index, number in enumerate(given.pages):
        # Short words, so a long page stays within its bound. Two pages differ.
        content = " ".join([("ox", "ax")[index]] * given.words)
        page = ReadPage(number=number, text=content, framing="whole", legibility="clear")
        page_reader.answer = ReadPages(pages=[page], model="a-model")
        scan = ScanId(UUID(int=1000 * nth + index))
        _ = await reading.scan(READER, session_id(nth), scan, PHOTO, start)
    at = start + timedelta(hours=1)
    _ = await reading.complete_without_summary(READER, session_id(nth), at)
    assert await reading.pages_complete(READER, session_id(nth), "en") is None


async def answer_the_questions(
    reading: ReadingUseCases,
    assessment: AssessmentUseCases,
    nth: int,
    *,
    basic: int = 3,
    inferential: int = 2,
) -> None:
    """Assess reading session `nth` and answer all its questions, so many of each kind right."""
    while await assessment.assess_next() is not None:
        pass
    found = await reading.get(READER, session_id(nth))
    assert isinstance(found, ReadingSessionView)
    assert found.quiz is not None
    assert found.quiz.questions
    right = {"basic": basic, "inferential": inferential}
    for state in found.quiz.questions:
        question = state.question
        is_right = right[question.kind] > 0
        right[question.kind] -= 1
        option = question.right if is_right else (question.right + 1) % len(question.options)
        answered = await reading.answer(READER, session_id(nth), question.id, option)
        assert not isinstance(answered, Rejected)


async def over_time(
    statistics: StatisticsUseCases, principal: Account | None = None
) -> Sequence[SessionOverTime]:
    return await statistics.over_time(account(READER) if principal is None else principal)


def values(found: SessionOverTime) -> dict[str, int]:
    return {each.key: each.value for each in found.statistics}


UNDERSTOOD = {
    "reading_minutes": 20,
    "reading_speed": 100,
    "understanding": 100,
    "right_inferential_answers": 100,
}


@pytest.mark.requirement("STAT-004")
async def test_each_reading_session_comes_with_its_day_book_language_and_start(
    reading: ReadingUseCases,
    assessment: AssessmentUseCases,
    statistics: StatisticsUseCases,
    books: BookUseCases,
    book: BookId,
) -> None:
    dutch = await books.add(READER, "De kraai", "nl", 148)
    assert isinstance(dutch, Book)
    for nth, read_book in enumerate((book, dutch.id, book), start=1):
        await read_passage(reading, read_book, nth)
        await answer_the_questions(reading, assessment, nth, inferential=nth % 3)

    found = await over_time(statistics)

    assert [(each.book, each.language, each.day, each.starts_book) for each in found] == [
        (book, "en", day_of(1), True),
        (dutch.id, "nl", day_of(2), True),
        (book, "en", day_of(3), False),
    ]
    assert [values(each) for each in found] == [
        {**UNDERSTOOD, "right_inferential_answers": 50},
        UNDERSTOOD,
        {**UNDERSTOOD, "right_inferential_answers": 0},
    ]


@pytest.mark.requirement("STAT-004")
@pytest.mark.parametrize("role", ["reader", "parent"])
async def test_only_the_handed_in_reading_sessions_of_the_account_are_over_time(
    reading: ReadingUseCases,
    statistics: StatisticsUseCases,
    book: BookId,
    role: Role,
) -> None:
    await read(reading, book, 1)
    await read(reading, book, 2, hand_in=False)
    await read(reading, book, 3, reader=OTHER_READER)

    found = await over_time(statistics, account(READER, role=role))

    assert [each.day for each in found] == [day_of(1)]


@pytest.mark.requirement("STAT-004")
async def test_without_a_reading_session_there_is_nothing_over_time(
    reading: ReadingUseCases, statistics: StatisticsUseCases, book: BookId
) -> None:
    await read(reading, book, 1, hand_in=False)

    assert await over_time(statistics) == []


@pytest.mark.requirement("STAT-004")
async def test_only_the_newest_come_up_to_the_bound(
    reading: ReadingUseCases, statistics: StatisticsUseCases, book: BookId
) -> None:
    for nth in (1, 2, 3):
        await read(reading, book, nth)

    found = await statistics.over_time(account(READER), most=2)

    # The book was started by the one that is left out.
    assert [(each.day, each.starts_book) for each in found] == [
        (day_of(2), False),
        (day_of(3), False),
    ]


@pytest.mark.requirement("STAT-004")
async def test_the_reading_sessions_come_in_the_order_of_their_starts(
    reading: ReadingUseCases, statistics: StatisticsUseCases, book: BookId
) -> None:
    for nth in (3, 1, 2):
        await read(reading, book, nth)

    found = await over_time(statistics)

    assert [each.day for each in found] == [day_of(1), day_of(2), day_of(3)]


@pytest.mark.requirement("STAT-004")
async def test_a_reading_session_without_a_photo_has_its_reading_time_only(
    reading: ReadingUseCases, statistics: StatisticsUseCases, book: BookId
) -> None:
    await read(reading, book, 1)

    (found,) = await over_time(statistics)

    assert values(found) == {"reading_minutes": 20}


@pytest.mark.requirement("STAT-004")
async def test_before_the_questions_are_answered_there_is_no_understanding_and_no_speed(
    reading: ReadingUseCases,
    assessment: AssessmentUseCases,
    statistics: StatisticsUseCases,
    book: BookId,
) -> None:
    await read_passage(reading, book, 1)
    while await assessment.assess_next() is not None:
        pass

    (found,) = await over_time(statistics)

    assert values(found) == {"reading_minutes": 20}


@pytest.mark.requirement("STAT-001", "STAT-004")
async def test_two_wrong_answers_of_three_leave_the_understanding_and_take_the_speed(
    reading: ReadingUseCases,
    assessment: AssessmentUseCases,
    statistics: StatisticsUseCases,
    book: BookId,
) -> None:
    await read_passage(reading, book, 1)
    await answer_the_questions(reading, assessment, 1, basic=1)

    (found,) = await over_time(statistics)

    assert values(found) == {
        "reading_minutes": 20,
        "understanding": 33,
        "right_inferential_answers": 100,
    }


@pytest.mark.requirement("STAT-001", "STAT-004")
async def test_a_stated_reading_time_changes_the_time_and_the_speed(
    reading: ReadingUseCases,
    assessment: AssessmentUseCases,
    statistics: StatisticsUseCases,
    book: BookId,
) -> None:
    await read_passage(reading, book, 1)
    await answer_the_questions(reading, assessment, 1)
    _ = await reading.state_reading_time(READER, session_id(1), 10)

    (found,) = await over_time(statistics)

    assert values(found) == {**UNDERSTOOD, "reading_minutes": 10, "reading_speed": 200}


@pytest.mark.requirement("STAT-001", "STAT-004")
async def test_a_missing_page_counts_in_the_speed_over_time(
    reading: ReadingUseCases,
    assessment: AssessmentUseCases,
    statistics: StatisticsUseCases,
    book: BookId,
) -> None:
    await read_passage(reading, book, 1, Passage(words=1000, pages=(11, 13)))
    await answer_the_questions(reading, assessment, 1)

    (found,) = await over_time(statistics)

    assert values(found)["reading_speed"] == 150


@pytest.mark.requirement("STAT-004")
async def test_a_deleted_book_takes_its_reading_sessions_away(
    reading: ReadingUseCases,
    statistics: StatisticsUseCases,
    books: BookUseCases,
    book: BookId,
) -> None:
    await read(reading, book, 1)
    assert await books.delete(account(READER), book) is None

    assert await over_time(statistics) == []


@pytest.mark.requirement("STAT-005")
async def test_a_reading_session_without_a_day_gets_the_utc_date_of_its_start(
    reading: ReadingUseCases,
    statistics: StatisticsUseCases,
    database: MemoryDatabase,
    book: BookId,
) -> None:
    # 23:00 on the 14th, five hours behind UTC.
    at = datetime(2026, 3, 14, 23, 0, tzinfo=timezone(timedelta(hours=-5)))
    await read_passage(reading, book, 1, Passage(at=at))
    (with_day,) = await over_time(statistics)
    session = database.state.sessions[session_id(1)]
    database.state.sessions[session_id(1)] = replace(session, day=None)

    (without,) = await over_time(statistics)

    assert (with_day.day, without.day) == (date(2026, 3, 14), date(2026, 3, 15))


@pytest.mark.requirement("STAT-002", "STAT-004")
async def test_a_reading_session_with_basic_questions_only_has_no_share(
    reading: ReadingUseCases,
    assessment: AssessmentUseCases,
    statistics: StatisticsUseCases,
    book: BookId,
) -> None:
    await read_passage(reading, book, 1, Passage(goals=()))
    await answer_the_questions(reading, assessment, 1)

    (found,) = await over_time(statistics)

    assert values(found) == {"reading_minutes": 20, "reading_speed": 100, "understanding": 100}
