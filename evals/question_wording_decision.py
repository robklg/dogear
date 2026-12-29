"""The decision rule: whether a rewording makes questions natural and leaves them the same.

14 Dutch and 12 English cases, each asked twice as the worker asks, for three
basic and two inferential questions in the other of the two languages: 52
answers of `present`, the questions before a rewording. Each candidate rewords
each answer as the worker does. A direction is the language of the book. One
judge says of each question, without the book and without the variant, whether
its wording is natural. Another says of each question that a candidate changed
whether it still asks the same and offers the same options in the same order.

The questions of a candidate are those that the worker would answer with: the
reworded ones, and the first ones where the rewording is not usable. A
rewording is usable when the worker takes it for every question, within the
time that the worker waits. A candidate holds when:

- `natural`: in each direction, at most 6 of 100 of its questions are judged
  not natural;
- `gain`: over both directions, the share of its questions that are not
  natural is at most half of that of `present`;
- `meaning`: over both directions, at most 2 of 100 of its questions are
  judged changed in what they ask, in what an option says or in the order of
  the options;
- `usable`: at least 95 of 100 of its requests give a usable rewording;
- `wait`: the median wait of its usable answers is at most 10,000 ms, rounded
  up to a millisecond.

A part with nothing to count does not hold. Among those that hold: the fewest
questions that are not natural; a difference of at most 2 is a tie, which goes
to the lower cost and then to the order of the candidates.

Nothing is decided when a judge is right on fewer than 9 of 10 of its pairs
(the judge of the wording in each language), when the run stopped at its
bound, when the service rejected a request, or when `present` or a candidate
lacks a reply or a judgement on more than 3 of its 52 answers. A run on some
cases lacks more, so it decides nothing.

Questions about a text in the same language are judged not natural on 2 or 3
of 100, so 6 leaves room for chance and no more. A changed question is marked
wrong for a reader who was right, so it has the strictest limit.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Literal

# The language of the book. The questions are in the other one.
type Direction = Literal["nl", "en"]
DIRECTIONS: tuple[Direction, ...] = ("nl", "en")

WHOLE_SET = 52
MOST_LACKING = 3
# The share of its pairs on which a judge has to be right.
LEAST_RIGHT = (9, 10)
# Shares in points of 100.
MOST_UNNATURAL = 6
MOST_CHANGED = 2
LEAST_USABLE = 95
# The share of `present` that is not natural is at least this many times that of a candidate.
GAIN = 2
MEDIAN_MS = 10_000
# The difference in questions that are not natural that still is a tie.
TIE = 2

type Part = Literal["natural", "gain", "meaning", "usable", "wait"]


@dataclass(frozen=True)
class Wording:
    """The questions of one variant that are judged, and those of them that are not natural."""

    questions: Mapping[Direction, int]
    unnatural: Mapping[Direction, int]

    @property
    def all_questions(self) -> int:
        return sum(self.questions.values())

    @property
    def all_unnatural(self) -> int:
        return sum(self.unnatural.values())


@dataclass(frozen=True)
class Standing:
    """What one candidate did."""

    name: str
    wording: Wording
    # Of its judged questions, those that are judged changed.
    changed: int
    # Its requests with a reply, and those of them with a usable rewording.
    asked: int
    usable: int
    # None without a usable answer.
    median_ms: int | None
    cost: float


def decides(lacking: int) -> bool:
    return lacking <= MOST_LACKING


def judge_passes(right: int, pairs: int) -> bool:
    held, whole = LEAST_RIGHT
    return pairs > 0 and whole * right >= held * pairs


def failed_parts(candidate: Standing, present: Wording) -> tuple[Part, ...]:
    """The parts of the rule that do not hold."""
    own = candidate.wording
    held: tuple[tuple[Part, bool], ...] = (
        (
            "natural",
            all(
                own.questions.get(direction, 0) > 0
                and 100 * own.unnatural.get(direction, 0)
                <= MOST_UNNATURAL * own.questions.get(direction, 0)
                for direction in DIRECTIONS
            ),
        ),
        (
            "gain",
            own.all_questions > 0
            and present.all_questions > 0
            and GAIN * own.all_unnatural * present.all_questions
            <= present.all_unnatural * own.all_questions,
        ),
        (
            "meaning",
            own.all_questions > 0 and 100 * candidate.changed <= MOST_CHANGED * own.all_questions,
        ),
        (
            "usable",
            candidate.asked > 0 and 100 * candidate.usable >= LEAST_USABLE * candidate.asked,
        ),
        ("wait", candidate.median_ms is not None and candidate.median_ms <= MEDIAN_MS),
    )
    return tuple(part for part, holds in held if not holds)


def choose(standings: Sequence[Standing], present: Wording, *, complete: bool) -> Standing | None:
    """The candidate that holds and ranks first; the order of `standings` breaks a tie."""
    held = [one for one in standings if not failed_parts(one, present)]
    if not (complete and held):
        return None
    fewest = min(one.wording.all_unnatural for one in held)
    tied = [one for one in held if one.wording.all_unnatural - fewest <= TIE]
    return min(tied, key=lambda one: one.cost)
