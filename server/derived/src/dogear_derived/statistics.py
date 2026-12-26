"""The statistics of reading sessions.

The one place for their keys. A statistic is added with its value for one reading
session and its sum here, then its entry in web/src/logic/statistics.ts and its
name in web/src/messages/en.ts and nl.ts.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import timedelta
from typing import Literal

from dogear_derived.score import Score, Unit

type StatisticKey = Literal["reading_sessions", "reading_minutes", "pages"] | Unit


@dataclass(frozen=True, slots=True)
class Statistic:
    key: StatisticKey
    value: int


@dataclass(frozen=True, slots=True)
class Statistics:
    """What one reading session, or several together, amount to. Never stored."""

    reading_sessions: int = 0
    reading_time: timedelta = timedelta(0)
    pages: int = 0
    stars: int = 0
    points: int = 0


def of_session(reading_time: timedelta, pages: int, score: Score) -> Statistics:
    return Statistics(
        reading_sessions=1,
        reading_time=reading_time,
        pages=pages,
        stars=score.amount if score.unit == "stars" else 0,
        points=score.amount if score.unit == "points" else 0,
    )


def total(each: Sequence[Statistics], pages: int) -> Statistics:
    """The statistics of reading sessions together.

    `pages` is what they read together: a page that two of them share counts once,
    so their sum can be higher.
    """
    return Statistics(
        reading_sessions=sum(one.reading_sessions for one in each),
        reading_time=sum((one.reading_time for one in each), timedelta(0)),
        pages=pages,
        stars=sum(one.stars for one in each),
        points=sum(one.points for one in each),
    )


def as_statistics(statistics: Statistics) -> Sequence[Statistic]:
    """Each as a key and a whole number. A score is left out where there is none."""
    found = [
        Statistic("reading_sessions", statistics.reading_sessions),
        Statistic("reading_minutes", statistics.reading_time // timedelta(minutes=1)),
        Statistic("pages", statistics.pages),
    ]
    # A reading session earns at least one star, so zero means there is none.
    scores: Sequence[tuple[Unit, int]] = (
        ("stars", statistics.stars),
        ("points", statistics.points),
    )
    found.extend(Statistic(unit, amount) for unit, amount in scores if amount)
    return found
