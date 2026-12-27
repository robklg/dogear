"""Which days count for a streak, and the runs of them.

The one place for the reading time that makes a streak day.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, timedelta

# Of one reading session.
READING_TIME_OF_A_STREAK_DAY = timedelta(minutes=15)


@dataclass(frozen=True, slots=True)
class Streak:
    """A run of streak days without a gap."""

    days: int
    last_day: date


def makes_streak_day(reading_time: timedelta) -> bool:
    """Whether a reading session of this reading time makes its day a streak day."""
    return reading_time >= READING_TIME_OF_A_STREAK_DAY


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
