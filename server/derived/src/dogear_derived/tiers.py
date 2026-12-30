"""The tier of an account, from its age and from what a parent gave it.

The one place for the age limits.
"""

from collections.abc import Mapping
from datetime import date
from typing import Final

from dogear_domain.accounts import TIERS, Account, BirthDate, Tier

# The age from which a reader has each tier, on their birthday.
AGE_FROM: Final[Mapping[Tier, int]] = {"starter": 0, "explorer": 9, "navigator": 12}


def age_on(born: BirthDate, day: date) -> int:
    """The age in whole years. A birthday on 29 February counts from 1 March in other years."""
    return day.year - born.year - ((day.month, day.day) < (born.month, born.day))


def tier_by_age(born: BirthDate, day: date) -> Tier:
    age = age_on(born, day)
    # A birth date of tomorrow gives an age below zero, which has the lowest tier.
    found: Tier = "starter"
    for tier in TIERS:
        if age >= AGE_FROM[tier]:
            found = tier
    return found


def ages_of(tier: Tier) -> tuple[int, int | None]:
    """The youngest and the oldest age of a tier. The highest tier has no oldest one."""
    above = TIERS[TIERS.index(tier) + 1 :]
    return AGE_FROM[tier], AGE_FROM[above[0]] - 1 if above else None


def tier_of(account: Account, day: date) -> Tier:
    """The tier a parent gave, above or below that of the age, else that of the age.

    An account with neither has the highest tier, so nothing is asked less of it.
    """
    if account.given_tier is not None:
        return account.given_tier
    if account.birth_date is None:
        return TIERS[-1]
    return tier_by_age(account.birth_date, day)
