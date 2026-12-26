from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest

from dogear_derived.reading import since_last_finish
from dogear_derived.score import Score
from dogear_derived.statistics import Statistic, as_statistics, of_session, total
from dogear_domain.identifiers import AccountId, BookId, ReadingSessionId
from dogear_domain.reading import CompletedWithoutSummary, FinishedBook

START = datetime(2026, 3, 1, 16, 0, tzinfo=UTC)
MINUTE = timedelta(minutes=1)
READER = AccountId(UUID(int=1))
FOX = BookId(UUID(int=10))
CROW = BookId(UUID(int=11))


def session(nth: int, day: int, book: BookId = FOX) -> CompletedWithoutSummary:
    stopped_at = START + timedelta(days=day)
    return CompletedWithoutSummary(
        ReadingSessionId(UUID(int=100 + nth)),
        READER,
        book,
        stopped_at - 20 * MINUTE,
        stopped_at=stopped_at,
        completed_at=stopped_at + MINUTE,
    )


@pytest.mark.requirement("SES-011")
@pytest.mark.parametrize(
    ("finish", "counts"),
    [(-MINUTE, True), (timedelta(0), True), (MINUTE, False)],
    ids=["finished before the stop", "finished at the stop", "finished after the stop"],
)
def test_a_finish_of_the_book_starts_the_selection_afresh(
    finish: timedelta, *, counts: bool
) -> None:
    only = session(1, day=1)
    finished = FinishedBook(READER, FOX, only.stopped_at + finish)

    assert since_last_finish([only], [finished], FOX) == ([only] if counts else [])


@pytest.mark.requirement("SES-011")
def test_the_selection_holds_each_reading_session_of_the_book_since_the_last_finish() -> None:
    before, between, after = session(1, day=1), session(2, day=3), session(3, day=5)
    other = session(4, day=5, book=CROW)
    finishes = [
        FinishedBook(READER, FOX, START + timedelta(days=4)),
        FinishedBook(READER, FOX, START + timedelta(days=2)),
        FinishedBook(READER, CROW, START + timedelta(days=6)),
    ]

    assert since_last_finish([before, between, after, other], finishes, FOX) == [after]
    assert since_last_finish([before, between, other], [], FOX) == [before, between]


@pytest.mark.requirement("SES-011")
def test_no_reading_session_gives_zeros_and_no_score() -> None:
    assert as_statistics(total([], 0)) == [
        Statistic("reading_sessions", 0),
        Statistic("reading_minutes", 0),
        Statistic("pages", 0),
    ]


@pytest.mark.requirement("SES-011")
def test_the_statistics_of_reading_sessions_are_summed() -> None:
    half = timedelta(seconds=30)
    one = of_session(10 * MINUTE + half, 3, Score("stars", 2, None))
    two = of_session(5 * MINUTE + half, 4, Score("stars", 3, 100))

    # The times are summed before they are cut to whole minutes.
    # The pages are those read together: the two share one.
    assert as_statistics(total([one, two], 6)) == [
        Statistic("reading_sessions", 2),
        Statistic("reading_minutes", 16),
        Statistic("pages", 6),
        Statistic("stars", 5),
    ]


@pytest.mark.requirement("SES-011")
def test_points_are_a_statistic_of_their_own() -> None:
    one = of_session(MINUTE, 0, Score("points", 10, None))

    assert as_statistics(one)[-1] == Statistic("points", 10)
    assert "stars" not in {each.key for each in as_statistics(one)}
