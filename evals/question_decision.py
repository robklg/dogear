"""The decision rule: whether the rubric writes a question of a stated kind.

All four parts hold:

- at least 90 % of the basic questions are judged basic;
- at least 80 % of the inferential questions are judged inferential;
- for at least 95 % of all questions the marked option is the only one judged
  right;
- at least 90 % of the answers are usable: the exact numbers and, for each
  question, a quote that is in the passage.

A request that the service did not answer, and an answer that the judge did not
judge, count in no part. Nothing is decided when more than two of the 21
requests of the set lack an answer or a judgement.

A question judged basic instead of inferential costs practice and no figure,
and a wrong key misleads a reader, so the second part asks less than the third.
"""

from dataclasses import dataclass
from typing import Literal

WHOLE_SET = 21
MOST_LACKING = 2

type Part = Literal["basic", "inferential", "one right", "usable"]


@dataclass(frozen=True)
class QuestionStanding:
    """What the judge said of the questions, over all answers that count."""

    basic: int
    judged_basic: int
    inferential: int
    judged_inferential: int
    questions: int
    # The questions whose marked option is the only one judged right.
    one_right: int
    # The answers that count, and those of them that are usable.
    answers: int
    usable: int
    # The requests of the set without an answer or a judgement.
    lacking: int


def decides(standing: QuestionStanding) -> bool:
    return standing.lacking <= MOST_LACKING


def failed_parts(standing: QuestionStanding) -> tuple[Part, ...]:
    """The parts of the rule that do not hold. A part with nothing to count does not."""
    parts: tuple[tuple[Part, int, int, int], ...] = (
        ("basic", standing.judged_basic, standing.basic, 90),
        ("inferential", standing.judged_inferential, standing.inferential, 80),
        ("one right", standing.one_right, standing.questions, 95),
        ("usable", standing.usable, standing.answers, 90),
    )
    return tuple(
        part for part, held, whole, least in parts if not whole or 100 * held < least * whole
    )
