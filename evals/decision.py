"""The decision rule of `CLAUDE.md`."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

# Of the three repetitions of a case.
ENOUGH = 2
# A choice rests on this many complete repetitions or more.
REPETITIONS_NEEDED = 2


@dataclass(frozen=True)
class Standing:
    """What a configuration did, in cases and per reading session."""

    name: str
    found: int
    faults: int
    accused: int
    needless: int
    seconds: float
    cost: float


def majority(votes: Sequence[bool]) -> bool | None:
    """Two repetitions say so, or each one that gave an answer; None without an answer."""
    if not votes:
        return None
    said = sum(votes)
    return said >= ENOUGH or said == len(votes)


def taking_part[Case](answered: Mapping[str, set[Case]], cases: int) -> tuple[list[str], set[Case]]:
    """The configurations with an answer for nine cases in ten, and the cases that all answered."""
    names = [name for name, held in answered.items() if held and 10 * len(held) >= 9 * cases]
    common = set[Case]().union(*(answered[name] for name in names))
    for name in names:
        common &= answered[name]
    return names, common


def passes(standing: Standing) -> bool:
    return standing.faults > 0 and 10 * standing.found >= 7 * standing.faults


def decide(standings: Sequence[Standing]) -> Standing | None:
    passing = [standing for standing in standings if passes(standing)]
    if not passing:
        return None
    fewest = min(standing.accused for standing in passing)
    tied = [standing for standing in passing if standing.accused <= fewest + 1]
    return min(tied, key=lambda standing: (standing.needless, standing.seconds, standing.cost))
