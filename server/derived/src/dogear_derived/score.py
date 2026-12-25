"""The score of one reading session, from its reading time and understanding.

The one place for the rule of the score and for what a tier decides about it.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import timedelta
from typing import Literal

from dogear_domain.accounts import Tier
from dogear_domain.assessment import MOST_QUESTIONS, Answer, Assessment

type Unit = Literal["stars", "points"]

TIME_OF_A_STAR = timedelta(minutes=5)
# The extra stars from each understanding, the highest first.
EXTRA_STARS = ((80, 2), (60, 1))
POINTS_OF_A_STAR = 10
FULL = 100


@dataclass(frozen=True, slots=True)
class Score:
    unit: Unit
    amount: int
    understanding: int | None


def understanding(assessment: Assessment | None, answers: Sequence[Answer]) -> int | None:
    """From 0 to 100, once every question of the assessment has its answer."""
    if assessment is None:
        return None
    chosen = {answer.question: answer.option for answer in answers}
    if any(question.id not in chosen for question in assessment.questions):
        return None
    wrong = sum(chosen[question.id] != question.right for question in assessment.questions)
    return round(FULL - wrong * FULL / MOST_QUESTIONS)


def score(read: timedelta, tier: Tier, understood: int | None, *, photographed: bool) -> Score:
    """The stars or points of a reading session.

    Without a photo of pages nothing shows what was read, so the time does not count.
    """
    stars = 1
    if photographed:
        stars = max(1, read // TIME_OF_A_STAR)
        stars += next((extra for least, extra in EXTRA_STARS if (understood or 0) >= least), 0)
    if tier == "navigator":
        return Score("points", stars * POINTS_OF_A_STAR, understood)
    return Score("stars", stars, understood)


def asks_three(tier: Tier, *, has_summary: bool) -> bool:
    """Whether three questions are asked, whatever the summary says."""
    return tier != "navigator" or not has_summary
