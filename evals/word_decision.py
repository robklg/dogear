"""The decision rule: whether the words instructions of the worker explain a word.

Six invented passages name three words each, one of which does something in its
sentence with another word of it. Each passage is asked three times in two
variants: `present`, the wording of `assessment-3`, and `worker`, what the
worker asks. A judge says of each explanation whether it fits (it says what the
word means here), names (the word that the meaning depends on) and adds (a claim
that the key does not hold).

All five parts hold, counted on the variant `worker`:

- of the words that do something in their sentence, at least 75 % fit and name;
- of the ordinary words, at least 90 % fit;
- the share of the ordinary words that fit is at most 6 points of 100 below that
  of `present`;
- of the ordinary words, at most 6 % add;
- at least 95 % of the entries are usable: the core server would store them.

An unusable entry counts as a word that does not fit, name or add. A request
without an answer or a judgement counts nowhere. Nothing is decided when more
than two of the 36 answers of the set lack one.
"""

from dataclasses import dataclass
from typing import Literal

WHOLE_SET = 36
MOST_LACKING = 2
# Shares in points of 100.
LEAST_DOING = 75
LEAST_ORDINARY = 90
MOST_BELOW_PRESENT = 6
MOST_ADDS = 6
LEAST_USABLE = 95

type Part = Literal["doing", "ordinary", "against present", "adds", "usable"]


@dataclass(frozen=True)
class WordStanding:
    """The words of one variant, over all answers that count."""

    # The words that do something in their sentence, and those that fit and name.
    doing: int
    doing_held: int
    ordinary: int
    ordinary_fits: int
    ordinary_adds: int
    entries: int
    usable: int


def decides(lacking: int) -> bool:
    return lacking <= MOST_LACKING


def failed_parts(worker: WordStanding, present: WordStanding) -> tuple[Part, ...]:
    """The parts of the rule that do not hold. A part with nothing to count does not."""
    # The share of `present` less that of `worker`, over their common denominator.
    wholes = worker.ordinary * present.ordinary
    below = present.ordinary_fits * worker.ordinary - worker.ordinary_fits * present.ordinary
    held: tuple[tuple[Part, bool], ...] = (
        ("doing", 100 * worker.doing_held >= LEAST_DOING * worker.doing > 0),
        ("ordinary", 100 * worker.ordinary_fits >= LEAST_ORDINARY * worker.ordinary > 0),
        ("against present", wholes > 0 and 100 * below <= MOST_BELOW_PRESENT * wholes),
        ("adds", worker.ordinary > 0 and 100 * worker.ordinary_adds <= MOST_ADDS * worker.ordinary),
        ("usable", 100 * worker.usable >= LEAST_USABLE * worker.entries > 0),
    )
    return tuple(part for part, holds in held if not holds)
