"""Which days count for a streak, and the runs of them."""

from datetime import date, timedelta

import pytest

from dogear_derived.streak import (
    Streak,
    last_streak,
    longest_streak,
    makes_streak_day,
    streaks,
)


def march(day: int) -> date:
    return date(2026, 3, day)


@pytest.mark.requirement("STREAK-001")
@pytest.mark.parametrize(
    ("reading_time", "makes"),
    [
        (timedelta(0), False),
        (timedelta(minutes=14, seconds=59), False),
        (timedelta(minutes=15), True),
        (timedelta(minutes=16), True),
    ],
)
def test_a_reading_session_of_15_minutes_makes_a_streak_day(
    reading_time: timedelta, *, makes: bool
) -> None:
    assert makes_streak_day(reading_time) == makes


@pytest.mark.requirement("STREAK-001")
def test_without_a_day_there_is_no_streak() -> None:
    assert (streaks([]), last_streak([])) == ([], None)


@pytest.mark.requirement("STREAK-001")
def test_one_day_is_a_streak_of_one() -> None:
    assert last_streak([march(14)]) == Streak(1, march(14))


@pytest.mark.requirement("STREAK-001")
def test_days_in_a_row_are_one_streak() -> None:
    assert streaks([march(14), march(15), march(16)]) == [Streak(3, march(16))]


@pytest.mark.requirement("STREAK-001")
def test_a_gap_of_one_day_parts_two_streaks() -> None:
    days = [march(10), march(11), march(13)]

    assert streaks(days) == [Streak(2, march(11)), Streak(1, march(13))]
    assert last_streak(days) == Streak(1, march(13))


@pytest.mark.requirement("STREAK-001")
def test_the_days_can_be_in_any_order_and_twice() -> None:
    assert streaks([march(16), march(14), march(15), march(14)]) == [Streak(3, march(16))]


@pytest.mark.requirement("STREAK-001")
@pytest.mark.parametrize(
    "days",
    [
        (date(2026, 3, 31), date(2026, 4, 1)),
        (date(2028, 2, 28), date(2028, 2, 29), date(2028, 3, 1)),
        (date(2026, 12, 31), date(2027, 1, 1)),
    ],
)
def test_a_streak_runs_over_the_end_of_a_month_and_a_year(days: tuple[date, ...]) -> None:
    assert streaks(days) == [Streak(len(days), days[-1])]


@pytest.mark.requirement("THEME-003")
@pytest.mark.parametrize(
    ("days", "longest"),
    [
        ([], 0),
        ([march(14)], 1),
        ([march(1), march(3), march(4), march(5), march(9), march(10)], 3),
        ([march(14), march(14), march(15)], 2),
    ],
    ids=["none", "one day", "in the middle", "a day twice"],
)
def test_the_longest_streak_is_the_longest_run_of_days(days: list[date], longest: int) -> None:
    assert longest_streak(days) == longest
