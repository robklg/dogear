"""Which days count for a streak, and the runs of them.

The one place for the reading time that makes a streak day.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, timedelta

# Of all reading sessions of one day together.
READING_TIME_OF_A_STREAK_DAY = timedelta(minutes=15)


@dataclass(frozen=True, slots=True)
class Streak:
    """A run of streak days without a gap."""

    days: int
    last_day: date


def makes_streak_day(reading_time: timedelta) -> bool:
    """Whether this reading time of one day makes it a streak day."""
    return reading_time >= READING_TIME_OF_A_STREAK_DAY


def brings_to_streak_day(before: timedelta, own: timedelta) -> bool:
    """Whether a reading time makes a streak day of a day that was none after `before`."""
    return not makes_streak_day(before) and makes_streak_day(before + own)


def streaks(days: Iterable[date]) -> Sequence[Streak]:
    """Each run of consecutive streak days, the earliest first. A day can be given twice."""
    found: list[Streak] = []
    for day in sorted(set(days)):
        if found and (day - found[-1].last_day).days == 1:
            found[-1] = Streak(found[-1].days + 1, day)
        else:
            found.append(Streak(1, day))
    return found


def longest_streak(days: Iterable[date]) -> int:
    """The days of the longest run, however long ago, and 0 without a day."""
    return max((each.days for each in streaks(days)), default=0)


def last_streak(days: Iterable[date]) -> Streak | None:
    found = streaks(days)
    return found[-1] if found else None
