"""The decision rule for the second look at a page that was called cut off.

A target is a picture with one page that is known to be whole or to be really
cut. It is flagged when the first reading calls that page partial or clipped. An
answer of a second look is usable when it is in the format and names the page
that was asked about. A second look calls a page whole when all four edges are
clear. Only usable answers count in (a) and (b). A candidate holds when:

- (a) of the really cut pages at most 1 in 100 is called whole, over all cut
  pages and over those that are flagged, and neither is empty;
- (b) of the whole pages that are flagged at least half are called whole, and
  there is at least one;
- (c) at least nine requests in ten get a usable answer;
- (d) the median wait of the usable answers is at most 5,000 ms, rounded up to a
  millisecond.

Among those that hold: the fewest cut pages called whole over all cut pages,
then the most flagged whole pages called whole, then the lower cost, then the
order of the candidates. An incomplete run chooses nothing.
"""

from collections.abc import Sequence
from dataclasses import dataclass

# Of the cut pages, at most one in this many is called whole.
CUT_IN = 100
# Of the flagged whole pages, at least one in this many is called whole.
WHOLE_IN = 2
# Of ten requests, at least this many get a usable answer.
USABLE_IN_TEN = 9
MEDIAN_MS = 5000


@dataclass(frozen=True)
class Standing:
    """What one candidate did. The counts of pages are those of usable answers."""

    name: str
    cut: int
    cut_called_whole: int
    flagged_cut: int
    flagged_cut_called_whole: int
    flagged_whole: int
    flagged_whole_called_whole: int
    asked: int
    usable: int
    # None without a usable answer.
    median_ms: int | None
    cost: float


def _few_lost(called_whole: int, pages: int) -> bool:
    return pages > 0 and CUT_IN * called_whole <= pages


def parts(held: Standing) -> tuple[bool, bool, bool, bool]:
    """Whether the candidate meets (a), (b), (c) and (d)."""
    return (
        _few_lost(held.cut_called_whole, held.cut)
        and _few_lost(held.flagged_cut_called_whole, held.flagged_cut),
        held.flagged_whole > 0 and WHOLE_IN * held.flagged_whole_called_whole >= held.flagged_whole,
        held.asked > 0 and 10 * held.usable >= USABLE_IN_TEN * held.asked,
        held.median_ms is not None and held.median_ms <= MEDIAN_MS,
    )


def holds(held: Standing) -> bool:
    return all(parts(held))


def choose(standings: Sequence[Standing], *, complete: bool) -> Standing | None:
    """The candidate that holds and ranks first; the order of `standings` breaks a tie."""
    held = [one for one in standings if holds(one)]
    if not (complete and held):
        return None
    return min(
        held, key=lambda one: (one.cut_called_whole, -one.flagged_whole_called_whole, one.cost)
    )
