"""The statistics of reading sessions.

The one place for their keys. A statistic is added with its value for one reading
session here, and its sum where reading sessions are taken together, then its
entry in web/src/logic/statistics.ts and its name in web/src/messages/en.ts and
nl.ts.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import timedelta
from typing import Literal

from dogear_derived.score import Score
from dogear_derived.words import day_of
from dogear_domain.reading import HandedInReadingSession

type StatisticKey = Literal[
    "reading_sessions",
    "reading_minutes",
    "pages",
    "points",
    "reading_speed",
    "understanding",
    "right_inferential_answers",
    "words_learned",
    "days_read",
    "average_pages",
]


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
    points: int = 0
    days_read: int = 0
    average_pages: int = 0
    words_learned: int = 0


def days_read(sessions: Sequence[HandedInReadingSession]) -> int:
    """The different days of these reading sessions."""
    return len({day_of(session.day, session.started_at) for session in sessions})


def of_session(reading_time: timedelta, pages: int, score: Score | None) -> Statistics:
    return Statistics(
        reading_sessions=1,
        reading_time=reading_time,
        pages=pages,
        points=0 if score is None else score.points,
    )


def of_reading_session(
    reading_time: timedelta,
    speed: int | None,
    understanding: int | None,
    share: int | None,
    words_learned: int | None = None,
) -> Sequence[Statistic]:
    """What one reading session tells over time. One that it does not count for is left out.

    `share` is that of the right inferential answers.
    """
    found = [Statistic("reading_minutes", reading_time // timedelta(minutes=1))]
    values: tuple[tuple[StatisticKey, int | None], ...] = (
        ("reading_speed", speed),
        ("understanding", understanding),
        ("right_inferential_answers", share),
        ("words_learned", words_learned),
    )
    found.extend(Statistic(key, value) for key, value in values if value is not None)
    return found


def total(
    each: Sequence[Statistics], pages: int, days_read: int = 0, words_learned: int = 0
) -> Statistics:
    """The statistics of reading sessions together.

    `pages` is what they read together: a page that two of them share counts once,
    so their sum can be higher. The average of pages is over those with pages, rounded
    half up, and counts all pages of each.
    """
    with_pages = [one.pages for one in each if one.pages]
    number = len(with_pages)
    return Statistics(
        reading_sessions=sum(one.reading_sessions for one in each),
        reading_time=sum((one.reading_time for one in each), timedelta(0)),
        pages=pages,
        points=sum(one.points for one in each),
        days_read=days_read,
        average_pages=(2 * sum(with_pages) + number) // (2 * number) if number else 0,
        words_learned=words_learned,
    )


def as_statistics(statistics: Statistics) -> Sequence[Statistic]:
    """Each as a key and a whole number.

    The reading sessions, their time and their pages are always there. Each other one
    is left out while it is zero.
    """
    found = [
        Statistic("reading_sessions", statistics.reading_sessions),
        Statistic("reading_minutes", statistics.reading_time // timedelta(minutes=1)),
        Statistic("pages", statistics.pages),
    ]
    left_out_at_zero: tuple[tuple[StatisticKey, int], ...] = (
        ("points", statistics.points),
        ("days_read", statistics.days_read),
        ("average_pages", statistics.average_pages),
        ("words_learned", statistics.words_learned),
    )
    found.extend(Statistic(key, value) for key, value in left_out_at_zero if value)
    return found
