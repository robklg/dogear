"""The decision rule for the check whether a text runs on from page to page.

A gap is a break where a page is left out. The check has two uses:

- To withdraw a warning, it says "runs on" for at least 70 % of the next pages
  and for at most 5 % of the gaps.
- To raise a warning without page numbers, it says "does not" for at least 50 %
  of the gaps and for at most 0.5 % of the next pages.

A check with a median wait above 3 s takes no part. The fewest wrong answers
win. A difference of one is a tie, decided by the most right answers, then
waiting time, then cost. A check that passes both uses serves both.

The instructions are tuned on `texts/` and scored on `stories/`. The chosen check
also has to hold on some 20 consecutive photographed pages, which stay outside
the repository: at most one gap "runs on", and no next page "does not".
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass

# The longest median wait of a check that takes part.
MOST_SECONDS = 3.0


@dataclass(frozen=True)
class BreakStanding:
    """What a check said of the page breaks that it answered."""

    name: str
    # The breaks between two pages that follow each other.
    nexts: int
    nexts_run_on: int
    nexts_broken: int
    # The breaks where a page or two are left out.
    gaps: int
    gaps_broken: int
    gaps_run_on: int
    # The median wait, and the mean cost in dollars, of one break.
    seconds: float
    cost: float


@dataclass(frozen=True)
class BreakChoice:
    """The check for each use, or None where no check is good enough."""

    withdrawing: BreakStanding | None
    raising: BreakStanding | None


def takes_part(held: BreakStanding) -> bool:
    return held.nexts > 0 and held.gaps > 0 and held.seconds <= MOST_SECONDS


def passes_withdrawing(held: BreakStanding) -> bool:
    """At least 70 % of the next pages run on, and at most 5 % of the gaps."""
    right = 10 * held.nexts_run_on >= 7 * held.nexts
    return takes_part(held) and right and 20 * held.gaps_run_on <= held.gaps


def passes_raising(held: BreakStanding) -> bool:
    """At least 50 % of the gaps do not run on, and at most 0.5 % of the next pages."""
    right = 2 * held.gaps_broken >= held.gaps
    return takes_part(held) and right and 200 * held.nexts_broken <= held.nexts


def best(
    standings: Sequence[BreakStanding],
    wrong: Callable[[BreakStanding], int],
    right: Callable[[BreakStanding], int],
) -> BreakStanding | None:
    """The fewest wrong answers win; a difference of one is a tie."""
    if not standings:
        return None
    fewest = min(map(wrong, standings))
    tied = [held for held in standings if wrong(held) <= fewest + 1]
    return min(tied, key=lambda held: (-right(held), held.seconds, held.cost))


def choose(standings: Sequence[BreakStanding]) -> BreakChoice:
    withdrawing = [held for held in standings if passes_withdrawing(held)]
    raising = [held for held in standings if passes_raising(held)]
    both = best(
        [held for held in withdrawing if held in raising],
        lambda held: held.gaps_run_on + held.nexts_broken,
        lambda held: held.nexts_run_on + held.gaps_broken,
    )
    if both:
        return BreakChoice(both, both)
    return BreakChoice(
        best(withdrawing, lambda held: held.gaps_run_on, lambda held: held.nexts_run_on),
        best(raising, lambda held: held.nexts_broken, lambda held: held.gaps_broken),
    )
