"""The decision rule for the reading of pages: the orientation and the framing.

An upright photo is a whole photo of the key, not turned and not cut. A page of
a photo without an answer counts as not right, not whole and not clear. Photos
that `present` did not answer in a repetition are left out of the comparisons of
that repetition.

The words in order of a reading are the words of a reference reading that the
other reading has in the same order. The noise is this share between two upright
readings of `present`, over all pairs of its repetitions.

1. May the page reader be asked for the orientation? Yes when `orientation`
   keeps, on the upright photos, what `present` does: in each repetition at most
   one page number fewer is right, at most one whole page fewer is judged whole
   and at most one page more is not clear; over the three repetitions at most two
   whole pages fewer and two pages more not clear. In each repetition its text
   agrees with that of `present` as well as the noise, less at most one point in
   a hundred.
2. Turn or tell? Turn when, in each repetition, the right edge is named for at
   least 90 % of the turned photos and at most one upright photo is called
   turned. Else tell when, in each repetition, at least 90 % of the turned photos
   are called not upright, whatever the edge, and at most one upright photo is.
   Else neither passes.
3. Does the framing need a new sentence? Asked only when `orientation` passes 1
   and 2. Yes when `framing` judges in each repetition at least one whole page of
   the upright photos more as whole than `orientation`, and at least four more
   over the three; calls at most one cut page fewer `clipped` over the three;
   passes 1 in place of `orientation`; and passes the same line of 2.

An incomplete run chooses nothing.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from fractions import Fraction
from typing import Literal

REPETITIONS = 3
# One point in a hundred.
TEXT_MARGIN = Fraction(1, 100)
# Over the three repetitions.
MOST_WHOLE_LOST = 2
MOST_UNCLEAR_MORE = 2
FEWEST_GAINED = 4
MOST_CUT_LOST = 1

type Line = Literal["turn", "tell"]


@dataclass(frozen=True)
class Upright:
    """What was right on the upright photos that are compared."""

    numbers: int = 0
    whole: int = 0
    not_clear: int = 0


@dataclass(frozen=True)
class Turning:
    """The orientation that was named, over all photos."""

    turned: int = 0
    edge_right: int = 0
    called_not_upright: int = 0
    upright_called_turned: int = 0


@dataclass(frozen=True)
class Repetition:
    number: int
    own: Upright
    # What `present` had right on the same photos.
    present: Upright
    # The words in order of the upright readings of `present`; None without a photo to compare.
    agreement: Fraction | None
    turning: Turning
    # The cut pages, on photos and regions, that are called `clipped`.
    cut_clipped: int = 0


@dataclass(frozen=True)
class Standing:
    name: str
    repetitions: tuple[Repetition, ...]


@dataclass(frozen=True)
class Decision:
    asked: bool
    line: Line | None
    new_framing: bool


def keeps(held: Standing, noise: Fraction | None) -> bool:
    """Rule 1."""
    reps = held.repetitions
    if len(reps) != REPETITIONS or noise is None:
        return False
    once = all(
        one.own.numbers >= one.present.numbers - 1
        and one.own.whole >= one.present.whole - 1
        and one.own.not_clear <= one.present.not_clear + 1
        and one.agreement is not None
        and one.agreement >= noise - TEXT_MARGIN
        for one in reps
    )
    fewer_whole = sum(one.present.whole - one.own.whole for one in reps)
    more_unclear = sum(one.own.not_clear - one.present.not_clear for one in reps)
    return once and fewer_whole <= MOST_WHOLE_LOST and more_unclear <= MOST_UNCLEAR_MORE


def _nine_in_ten(named: int, turned: int) -> bool:
    return turned > 0 and 10 * named >= 9 * turned


def turns(held: Standing) -> bool:
    return len(held.repetitions) == REPETITIONS and all(
        _nine_in_ten(one.turning.edge_right, one.turning.turned)
        and one.turning.upright_called_turned <= 1
        for one in held.repetitions
    )


def tells(held: Standing) -> bool:
    return len(held.repetitions) == REPETITIONS and all(
        _nine_in_ten(one.turning.called_not_upright, one.turning.turned)
        and one.turning.upright_called_turned <= 1
        for one in held.repetitions
    )


def line_of(held: Standing) -> Line | None:
    """Rule 2."""
    if turns(held):
        return "turn"
    return "tell" if tells(held) else None


def gains(orientation: Standing, framing: Standing) -> Sequence[int]:
    pairs = zip(orientation.repetitions, framing.repetitions, strict=False)
    return [new.own.whole - old.own.whole for old, new in pairs]


def needs_new_framing(orientation: Standing, framing: Standing, noise: Fraction | None) -> bool:
    """Rule 3."""
    line = line_of(orientation)
    if line is None or not keeps(orientation, noise) or not keeps(framing, noise):
        return False
    gained = gains(orientation, framing)
    cut_lost = sum(one.cut_clipped for one in orientation.repetitions) - sum(
        one.cut_clipped for one in framing.repetitions
    )
    same_line = turns(framing) if line == "turn" else tells(framing)
    return (
        all(gain >= 1 for gain in gained)
        and sum(gained) >= FEWEST_GAINED
        and cut_lost <= MOST_CUT_LOST
        and same_line
    )


def decide(orientation: Standing, framing: Standing, noise: Fraction | None) -> Decision:
    return Decision(
        asked=keeps(orientation, noise),
        line=line_of(orientation),
        new_framing=needs_new_framing(orientation, framing, noise),
    )
