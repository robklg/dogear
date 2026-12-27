"""The score of one reading session, in points with its parts, and the balance of them.

The one place for the numbers of the rule and for the list of practices.
"""

from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from datetime import timedelta
from typing import Literal

from dogear_domain.assessment import BASIC_QUESTIONS, Answer, Assessment, Question

type PartKey = Literal[
    "reading", "streak", "summary", "inferential_questions", "unknown_words", "right_answers"
]

READING_POINTS = 10
READING_TIME_FOR_THEM = timedelta(minutes=5)
# For all reading sessions of one day together.
MOST_READING_TIME_A_DAY = timedelta(minutes=30)
# Once a day, beyond that limit.
POINTS_OF_A_DAY_IN_A_STREAK = 5
POINTS_OF_A_RIGHT_ANSWER = 1
MINUTE = timedelta(minutes=1)
# The understanding of a passage without a wrong answer.
FULL = 100
# With three basic questions, at most one wrong answer.
LEAST_UNDERSTANDING_HELD = 60


@dataclass(frozen=True, slots=True)
class DayDone:
    """What a reading session has on one of its days."""

    # The full minutes that handed-in reading sessions count before it on that day.
    minutes_before: int
    # Its part of the reading time.
    reading_time: timedelta
    # Whether it brings the day to a streak day, the day before being one (SCORE-007).
    earns_streak: bool = False


@dataclass(frozen=True, slots=True)
class Done:
    """What a reader did in a handed-in reading session, as far as the rule looks at it."""

    days: Sequence[DayDone]
    # Whether the reader is told the reading time. Until then it can still grow.
    told: bool
    summary: bool
    questions: Sequence[Question]
    answers: Sequence[Answer]
    # Whether the reader looked for unknown words, also where they named none.
    looked_for_words: bool = False


@dataclass(frozen=True, slots=True)
class Practice:
    """What a reader can do beside reading. It earns its points whatever its result."""

    key: PartKey
    points: int
    is_done: Callable[[Done], bool]


def wrote_a_summary(done: Done) -> bool:
    return done.summary


def answered_the_inferential_questions(done: Done) -> bool:
    asked = {question.id for question in done.questions if question.kind == "inferential"}
    return bool(asked) and asked <= {answer.question for answer in done.answers}


def looked_for_words(done: Done) -> bool:
    return done.looked_for_words


PRACTICES = (
    Practice("summary", 15, wrote_a_summary),
    Practice("inferential_questions", 5, answered_the_inferential_questions),
    Practice("unknown_words", 5, looked_for_words),
)


@dataclass(frozen=True, slots=True)
class Part:
    key: PartKey
    points: int
    # Whether the limit of the day left out part of it.
    limited: bool = False


@dataclass(frozen=True, slots=True)
class Score:
    parts: Sequence[Part]

    @property
    def points(self) -> int:
        return sum(part.points for part in self.parts)


def reading_points(
    before: int,
    own: int,
    points: int = READING_POINTS,
    time: timedelta = READING_TIME_FOR_THEM,
) -> int:
    """What `own` full minutes earn, after `before` full minutes on the same day.

    The points of the day so far are rounded down, so the parts of a day add up to what its
    minutes earn.
    """

    def earned(minutes: int) -> int:
        return min(minutes, MOST_READING_TIME_A_DAY // MINUTE) * points // (time // MINUTE)

    return earned(before + own) - earned(before)


def understanding(assessment: Assessment | None, answers: Sequence[Answer]) -> int | None:
    """From 0 to 100, once every basic question of the assessment has its answer."""
    if assessment is None:
        return None
    chosen = {answer.question: answer.option for answer in answers}
    basic = [question for question in assessment.questions if question.kind == "basic"]
    if any(question.id not in chosen for question in basic):
        return None
    wrong = sum(chosen[question.id] != question.right for question in basic)
    return round(FULL - wrong * FULL / BASIC_QUESTIONS)


def understanding_held(value: int | None) -> bool:
    """Whether the passage was understood well enough. An unknown understanding did not hold."""
    return value is not None and value >= LEAST_UNDERSTANDING_HELD


def right_inferential_share(assessment: Assessment | None, answers: Sequence[Answer]) -> int | None:
    """From 0 to 100, once every inferential question of the assessment has its answer."""
    if assessment is None:
        return None
    chosen = {answer.question: answer.option for answer in answers}
    asked = [question for question in assessment.questions if question.kind == "inferential"]
    if not asked or any(question.id not in chosen for question in asked):
        return None
    right = sum(chosen[question.id] == question.right for question in asked)
    return round(right * FULL / len(asked))


def score(done: Done) -> Score:
    """The points of a reading session, each part apart. A part that earned nothing is left out.

    The reading stays at zero where its time is told.
    """
    parts: list[Part] = []
    minutes = [(day.minutes_before, day.reading_time // MINUTE) for day in done.days]
    points = sum(reading_points(before, own) for before, own in minutes)
    if points or done.told:
        most = MOST_READING_TIME_A_DAY // MINUTE
        limited = any(own > 0 and before + own > most for before, own in minutes)
        parts.append(Part("reading", points, limited))
    streak_days = sum(day.earns_streak for day in done.days)
    # A reading time that can still change earns no extra.
    if done.told and streak_days:
        parts.append(Part("streak", streak_days * POINTS_OF_A_DAY_IN_A_STREAK))
    parts.extend(Part(each.key, each.points) for each in PRACTICES if each.is_done(done))
    chosen = {answer.question: answer.option for answer in done.answers}
    right = sum(chosen.get(question.id) == question.right for question in done.questions)
    if right:
        parts.append(Part("right_answers", right * POINTS_OF_A_RIGHT_ANSWER))
    return Score(tuple(parts))


def total_earned(scores: Iterable[Score], of_challenges: int = 0) -> int:
    """The points of the scores and of the met challenges."""
    return sum(each.points for each in scores) + of_challenges


def balance(earned: int, spent: int = 0) -> int:
    """What an account has left of its points, at least zero."""
    return max(0, earned - spent)
