from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest

from dogear_derived.reading import FinishedBookSessions, finished_book_sessions
from dogear_domain.identifiers import AccountId, BookId, ReadingSessionId
from dogear_domain.reading import CompletedWithoutSummary, FinishedBook

START = datetime(2026, 3, 1, 16, 0, tzinfo=UTC)
DAY = timedelta(days=1)
MINUTE = timedelta(minutes=1)
READER = AccountId(UUID(int=1))
FOX = BookId(UUID(int=10))
CROW = BookId(UUID(int=11))


def session(nth: int, stopped_at: datetime, book: BookId = FOX) -> CompletedWithoutSummary:
    return CompletedWithoutSummary(
        ReadingSessionId(UUID(int=100 + nth)),
        READER,
        book,
        stopped_at - 20 * MINUTE,
        stopped_at=stopped_at,
        completed_at=stopped_at + MINUTE,
    )


def finished(day: int, book: BookId = FOX) -> FinishedBook:
    return FinishedBook(READER, book, START + day * DAY)


def on_day(nth: int, day: int, book: BookId = FOX) -> CompletedWithoutSummary:
    return session(nth, START + day * DAY, book)


@pytest.mark.requirement("SES-012")
def test_no_finish_gives_no_finished_book() -> None:
    assert finished_book_sessions([on_day(1, 1)], []) == []


@pytest.mark.requirement("SES-012")
def test_a_finish_without_a_reading_session_gives_the_book_with_none() -> None:
    assert finished_book_sessions([], [finished(2)]) == [
        FinishedBookSessions(FOX, START + 2 * DAY, [])
    ]


@pytest.mark.requirement("SES-012")
@pytest.mark.parametrize(
    ("after", "stays"),
    [(-MINUTE, True), (timedelta(0), False), (MINUTE, False)],
    ids=["stopped before the finish", "stopped at the finish", "stopped after the finish"],
)
def test_a_book_is_finished_until_a_reading_session_stops_at_or_after_the_finish(
    after: timedelta, *, stays: bool
) -> None:
    only = session(1, START + 2 * DAY + after)

    found = finished_book_sessions([only], [finished(2)])

    assert found == ([FinishedBookSessions(FOX, START + 2 * DAY, [only])] if stays else [])


@pytest.mark.requirement("SES-012")
def test_the_last_of_several_finishes_counts() -> None:
    between = on_day(1, 3)

    for finishes in ([finished(2), finished(4)], [finished(4), finished(2)]):
        assert [each.finished_at for each in finished_book_sessions([between], finishes)] == [
            START + 4 * DAY
        ]


@pytest.mark.requirement("SES-012")
def test_each_book_is_taken_by_itself() -> None:
    crow = on_day(1, 3, CROW)

    found = finished_book_sessions([on_day(2, 5), crow], [finished(4), finished(4, CROW)])

    assert found == [FinishedBookSessions(CROW, START + 4 * DAY, [crow])]


@pytest.mark.requirement("SES-012")
def test_the_book_finished_last_comes_first() -> None:
    finishes = [finished(2), finished(4, CROW)]

    for order in (finishes, finishes[::-1]):
        assert [each.book for each in finished_book_sessions([], order)] == [CROW, FOX]


@pytest.mark.requirement("SES-012")
def test_books_finished_at_one_moment_are_ordered_by_their_id() -> None:
    finishes = [finished(2, CROW), finished(2)]

    assert [each.book for each in finished_book_sessions([], finishes)] == [FOX, CROW]


@pytest.mark.requirement("SES-013")
def test_all_reading_sessions_before_the_only_finish_count() -> None:
    first, second = on_day(1, 1), on_day(2, 2)

    (found,) = finished_book_sessions([second, first], [finished(3)])

    assert found.sessions == [first, second]


@pytest.mark.requirement("SES-013")
def test_of_two_finishes_only_the_reading_sessions_between_them_count() -> None:
    before, between = on_day(1, 1), on_day(2, 3)

    (found,) = finished_book_sessions([between, before], [finished(4), finished(2)])

    assert found.sessions == [between]


@pytest.mark.requirement("SES-013")
def test_a_reading_session_that_stopped_at_a_finish_counts_for_the_next() -> None:
    before, at_first = on_day(1, 1), on_day(2, 2)

    (found,) = finished_book_sessions([before, at_first], [finished(2), finished(4)])

    assert found.sessions == [at_first]


@pytest.mark.requirement("SES-013")
def test_a_finish_recorded_twice_keeps_the_reading_sessions_of_the_first() -> None:
    before, between = on_day(1, 1), on_day(2, 3)
    finishes = [finished(2), finished(4), finished(5)]

    (found,) = finished_book_sessions([before, between], finishes)

    assert (found.finished_at, found.sessions) == (START + 5 * DAY, [between])
