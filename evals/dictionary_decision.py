"""The decision rule: whether general words land, and whether the dictionary harms.

Six invented passages name five words each: two rare ones, one with several
meanings, used in a less usual one, one ordinary one and one general one, which
the passage does not hold. Each passage is asked three times in two variants:
`without` the entries of the dictionary and `with` them. A judge says of each
explanation whether it fits (it says what the word means) and whether it adds (a
claim that the key does not hold).

All seven parts hold:

- of the rare words, `with` at least 85 % fit;
- of the rare words, of the words with several meanings, of the ordinary words
  and of the general words, the share that fits `with` is at most 6 points of 100
  below that `without`;
- of the ordinary words, `with` at least 90 % fit;
- of the words of the passage, `with` at most 6 % add;
- `with`, at least 95 % of the entries are usable: the core server would store
  them;
- of the general words, `without` at least 85 % fit.

`general` decides whether general words land, `general with entries` whether the
dictionary harms them.

An unusable entry counts as a word that does not fit or add. A request without an
answer or a judgement counts nowhere. Nothing is decided when more than two of
the 36 answers of the set lack one.

A run measures the dictionary where it has an entry for at least 12 of the 18
rare and general words. Else it asks `without` alone, decides `general` alone and
may lack one of its 18 answers.

`help` stands beside the parts. A rare or general word that the dictionary holds
is missed when `without` gets it wrong in two or more of its repetitions. `helps`
means two missed words or more, of which `with` gets at least half right in two
repetitions or more. `not shown` means fewer than two missed words. Else `does
not help`.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

# The answers of one variant.
ANSWERS_OF_A_VARIANT = 18
MOST_LACKING = 2
MOST_LACKING_ALONE = 1
# The rare and general words with an entry that a measure of the dictionary needs.
LEAST_HELD = 12
HELD_OF = 18
# Shares in points of 100.
LEAST_RARE = 85
LEAST_ORDINARY = 90
MOST_BELOW = 6
MOST_ADDS = 6
LEAST_USABLE = 95
LEAST_GENERAL = 85
# Repetitions.
MISSED_AT = 2
REPAIRED_AT = 2
LEAST_MISSED = 2

type Part = Literal[
    "rare", "several", "ordinary", "general with entries", "adds", "usable", "general"
]
type Help = Literal["helps", "not shown", "does not help"]


@dataclass(frozen=True)
class Standing:
    """The words of one variant, over all answers that count, and those that fit."""

    rare: int
    rare_fits: int
    several: int
    several_fits: int
    ordinary: int
    ordinary_fits: int
    general: int
    general_fits: int
    # The words that the passage holds, and those whose explanation adds.
    passage: int
    passage_adds: int
    entries: int
    usable: int


@dataclass(frozen=True)
class Tally:
    """The repetitions of one word: wrong `without` the entries, right `with` them."""

    wrong_without: int
    right_with: int


def measures(held: int, words: int) -> bool:
    """Whether the dictionary holds enough of the rare and general words."""
    return words > 0 and held * HELD_OF >= LEAST_HELD * words


def decides(lacking: int, *, alone: bool) -> bool:
    return lacking <= (MOST_LACKING_ALONE if alone else MOST_LACKING)


def _at_least(share: int, fits: int, words: int) -> bool:
    return 100 * fits >= share * words > 0


def _not_below(fits: int, words: int, other_fits: int, other_words: int) -> bool:
    """Whether a share is at most `MOST_BELOW` points under the other, without rounding."""
    wholes = words * other_words
    return wholes > 0 and 100 * (other_fits * words - fits * other_words) <= MOST_BELOW * wholes


def failed_alone(alone: Standing) -> tuple[Part, ...]:
    """The part that the variant `without` decides by itself."""
    held = _at_least(LEAST_GENERAL, alone.general_fits, alone.general)
    return () if held else ("general",)


def failed_parts(helped: Standing, alone: Standing) -> tuple[Part, ...]:
    """The parts of the rule that do not hold. A part with nothing to count does not."""
    held: tuple[tuple[Part, bool], ...] = (
        (
            "rare",
            _at_least(LEAST_RARE, helped.rare_fits, helped.rare)
            and _not_below(helped.rare_fits, helped.rare, alone.rare_fits, alone.rare),
        ),
        (
            "several",
            _not_below(helped.several_fits, helped.several, alone.several_fits, alone.several),
        ),
        (
            "ordinary",
            _at_least(LEAST_ORDINARY, helped.ordinary_fits, helped.ordinary)
            and _not_below(
                helped.ordinary_fits, helped.ordinary, alone.ordinary_fits, alone.ordinary
            ),
        ),
        (
            "general with entries",
            _not_below(helped.general_fits, helped.general, alone.general_fits, alone.general),
        ),
        ("adds", helped.passage > 0 and 100 * helped.passage_adds <= MOST_ADDS * helped.passage),
        ("usable", _at_least(LEAST_USABLE, helped.usable, helped.entries)),
    )
    return (*(part for part, holds in held if not holds), *failed_alone(alone))


def missed(word: Tally) -> bool:
    return word.wrong_without >= MISSED_AT


def help_of(words: Sequence[Tally]) -> Help:
    """What help the dictionary gives on the rare and general words that it holds."""
    held = [word for word in words if missed(word)]
    if len(held) < LEAST_MISSED:
        return "not shown"
    repaired = sum(word.right_with >= REPAIRED_AT for word in held)
    return "helps" if 2 * repaired >= len(held) else "does not help"
