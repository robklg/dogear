"""The skills that a reader can improve.

A goal is a skill that was chosen. An account holds its goals, and a reading
session holds those of its start.
"""

from collections.abc import Iterable
from typing import Final, Literal

from dogear_domain.rejection import Rejected

type Skill = Literal["vocabulary", "comprehension", "reading_speed"]
# The order in which goals are held.
SKILLS: Final[tuple[Skill, ...]] = ("vocabulary", "comprehension", "reading_speed")

type GoalsRejection = Literal["goals_empty"]


def skill_named(name: str) -> Skill | None:
    return next((skill for skill in SKILLS if skill == name), None)


def goals_of(skills: Iterable[Skill]) -> tuple[Skill, ...]:
    """Each of the skills once, in the order of ``SKILLS``."""
    chosen = frozenset(skills)
    return tuple(skill for skill in SKILLS if skill in chosen)


def parse_goals(skills: Iterable[Skill]) -> tuple[Skill, ...] | Rejected[GoalsRejection]:
    """The goals that an account chooses: at least one."""
    goals = goals_of(skills)
    if not goals:
        return Rejected("goals_empty")
    return goals
