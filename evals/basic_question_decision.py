"""The decision rule: whether a reader who followed a passage answers its basic questions.

Six invented passages, each with a gist, what a reader who followed it tells from
memory, and a summary of one half. Each passage is asked three times in two
wordings, `present`, that of `assessment-5`, and `worker`, what the worker asks,
with the summary and without it. A model that has not read the passage answers
each question from the gist and again without any text.

All five parts hold, counted on the wording `worker`:

- `followed`: at least 70 % of the questions are answered right from the gist;
- `followed without a story`: the same, on the passages that inform or argue;
- `guessed`: at most 50 % are answered right without a text;
- `guessed against present`: that share is at most 10 points of 100 above that
  of `present`;
- `usable`: at least 90 % of the answers are usable: the core server would take
  them.

An unusable answer counts in `usable` alone. An answer without a reply, and one
that is not rated, count in no part. Nothing is decided when more than two of
the 36 answers of a wording lack one, when the run stopped at its bound, when
the service rejected a request, or when the answering model did not pass its
check: at least 7 of the 8 questions on a gist and 3 of the 4 without a text as
their key says.

Beside the parts, `gain` compares `followed` of all questions with that of
`present`, 10 points or more either way. `summary` compares, in each wording,
the share of the questions whose quote stands in the half that the summary
tells, with the summary and without it, more than 20 points either way. It
decides on no wording.

A passage is followed with two of three questions right, and a gist holds less
than the memory of a reader, so `followed` asks 70 %. With one question in four
that gives itself away and the others guessed, half are right.
"""

from dataclasses import dataclass
from typing import Literal

WHOLE_SET = 36
MOST_LACKING = 2
# The questions of the check, and how many of them are answered as the key says.
LEAST_SETTLED = 7
LEAST_GUESSES = 3
# Shares in points of 100.
LEAST_FOLLOWED = 70
MOST_GUESSED = 50
MOST_ABOVE_PRESENT = 10
LEAST_USABLE = 90
LEAST_GAIN = 10
MOST_SHIFT = 20

type Part = Literal[
    "followed", "followed without a story", "guessed", "guessed against present", "usable"
]
type Gain = Literal["better", "worse", "not shown"]
type Shift = Literal["toward the summary", "away from the summary", "not shown"]


@dataclass(frozen=True)
class BasicStanding:
    """The questions and answers of one wording, over all that count."""

    # The questions of the rated answers.
    questions: int
    followed: int
    # Those on the passages that inform or argue, and those of them that are followed.
    without_story_questions: int
    followed_without_story: int
    guessed: int
    # The answers that are rated or unusable, and those of them that are usable.
    answers: int
    usable: int


def check_passes(settled: int, guesses: int) -> bool:
    return settled >= LEAST_SETTLED and guesses >= LEAST_GUESSES


def decides(lacking: int) -> bool:
    return lacking <= MOST_LACKING


def _above(held: int, whole: int, other: int, other_whole: int) -> int:
    """How far the first share is above the second, over their common denominator."""
    return 100 * (held * other_whole - other * whole)


def failed_parts(worker: BasicStanding, present: BasicStanding) -> tuple[Part, ...]:
    """The parts of the rule that do not hold. A part with nothing to count does not."""
    wholes = worker.questions * present.questions
    more = _above(worker.guessed, worker.questions, present.guessed, present.questions)
    held: tuple[tuple[Part, bool], ...] = (
        ("followed", 100 * worker.followed >= LEAST_FOLLOWED * worker.questions > 0),
        (
            "followed without a story",
            100 * worker.followed_without_story
            >= LEAST_FOLLOWED * worker.without_story_questions
            > 0,
        ),
        (
            "guessed",
            worker.questions > 0 and 100 * worker.guessed <= MOST_GUESSED * worker.questions,
        ),
        ("guessed against present", wholes > 0 and more <= MOST_ABOVE_PRESENT * wholes),
        ("usable", 100 * worker.usable >= LEAST_USABLE * worker.answers > 0),
    )
    return tuple(part for part, holds in held if not holds)


def gain(worker: BasicStanding, present: BasicStanding) -> Gain:
    wholes = worker.questions * present.questions
    more = _above(worker.followed, worker.questions, present.followed, present.questions)
    if wholes and more >= LEAST_GAIN * wholes:
        return "better"
    if wholes and -more >= LEAST_GAIN * wholes:
        return "worse"
    return "not shown"


def summary_shift(with_it: tuple[int, int], without: tuple[int, int]) -> Shift:
    """Each side is the questions whose quote stands in the told half, and all questions."""
    wholes = with_it[1] * without[1]
    more = _above(*with_it, *without)
    if more > MOST_SHIFT * wholes:
        return "toward the summary"
    if -more > MOST_SHIFT * wholes:
        return "away from the summary"
    return "not shown"
