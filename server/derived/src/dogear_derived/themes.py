"""The further themes: what each takes, who owns it and when a purchase is refused.

The one place for the list of further themes and the numbers of their rules.
"""

from collections.abc import Callable, Iterable
from collections.abc import Set as AbstractSet
from dataclasses import dataclass
from typing import Literal

from dogear_domain.accounts import FREE_THEMES, Theme, ThemePurchaseRejection
from dogear_domain.reading import FinishedBook

# What 20 minutes of reading a day earn in a week, with a day in a streak and some practice.
POINTS_OF_A_WEEK = 350
WEEKS_OF_THE_FIRST = 2
WEEKS_OF_THE_SECOND = 4
WEEKS_OF_THE_THIRD = 6
DAYS_OF_THE_STREAK = 30
BOOKS_FINISHED = 5
CHALLENGES_MET = 5

type ConditionKind = Literal["streak_days", "finished_books", "met_challenges"]


@dataclass(frozen=True, slots=True)
class Reached:
    """What the reading of an account reached, as far as a condition looks at it."""

    longest_streak: int
    # Different books, also those that are read again since.
    finished_books: int
    met_challenges: int


@dataclass(frozen=True, slots=True)
class Condition:
    """What earns a theme: the number that `reached` gives is at least the target."""

    kind: ConditionKind
    target: int
    reached: Callable[[Reached], int]


@dataclass(frozen=True, slots=True)
class Entry:
    """A further theme, with the price for which it is sold or the condition that earns it."""

    theme: Theme
    price: int | None = None
    condition: Condition | None = None


def longest_streak_of(reached: Reached) -> int:
    return reached.longest_streak


def finished_books_of(reached: Reached) -> int:
    return reached.finished_books


def met_challenges_of(reached: Reached) -> int:
    return reached.met_challenges


FURTHER_THEMES = (
    Entry("meadow", price=WEEKS_OF_THE_FIRST * POINTS_OF_A_WEEK),
    Entry("deep_sea", price=WEEKS_OF_THE_SECOND * POINTS_OF_A_WEEK),
    Entry("strawberry", price=WEEKS_OF_THE_THIRD * POINTS_OF_A_WEEK),
    Entry("campfire", condition=Condition("streak_days", DAYS_OF_THE_STREAK, longest_streak_of)),
    Entry("treasure_map", condition=Condition("finished_books", BOOKS_FINISHED, finished_books_of)),
    Entry(
        "northern_lights",
        condition=Condition("met_challenges", CHALLENGES_MET, met_challenges_of),
    ),
)


def entry_of(theme: Theme) -> Entry | None:
    """The entry of a further theme. Light and dark have none."""
    return next((entry for entry in FURTHER_THEMES if entry.theme == theme), None)


def is_owned(theme: Theme, bought: AbstractSet[Theme], reached: Reached) -> bool:
    if theme in FREE_THEMES or theme in bought:
        return True
    entry = entry_of(theme)
    if entry is None or entry.condition is None:
        return False
    return entry.condition.reached(reached) >= entry.condition.target


def books_finished(finishes: Iterable[FinishedBook]) -> int:
    """The number of different books that were finished."""
    return len({each.book for each in finishes})


def purchase_refusal(
    theme: Theme, price: int, bought: AbstractSet[Theme], reached: Reached, balance: int
) -> ThemePurchaseRejection | None:
    """Why an account cannot buy the theme at the price that it confirmed, if it cannot."""
    if is_owned(theme, bought, reached):
        return "theme_owned"
    entry = entry_of(theme)
    if entry is None or entry.price != price:
        return "theme_not_for_sale"
    if price > balance:
        return "balance_too_low"
    return None
