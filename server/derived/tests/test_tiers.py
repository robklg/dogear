from datetime import date
from uuid import UUID

import pytest

from dogear_derived.tiers import tier_by_age, tier_of
from dogear_domain.accounts import Account, AccountName, BirthDate, Role, Tier
from dogear_domain.identifiers import AccountId


def account(born: date | None, given: Tier | None = None, role: Role = "reader") -> Account:
    return Account(
        id=AccountId(UUID(int=1)),
        name=AccountName("Bookworm"),
        role=role,
        birth_date=None if born is None else BirthDate(born),
        given_tier=given,
    )


@pytest.mark.requirement("TIER-001")
@pytest.mark.parametrize(
    ("born", "day", "tier"),
    [
        (date(2017, 3, 14), date(2026, 3, 13), "starter"),
        (date(2017, 3, 14), date(2026, 3, 14), "explorer"),
        (date(2014, 3, 14), date(2026, 3, 13), "explorer"),
        (date(2014, 3, 14), date(2026, 3, 14), "navigator"),
        (date(2016, 2, 29), date(2025, 2, 28), "starter"),
        (date(2016, 2, 29), date(2025, 3, 1), "explorer"),
        (date(2026, 3, 15), date(2026, 3, 14), "starter"),
    ],
    ids=[
        "day before 9",
        "9th birthday",
        "day before 12",
        "12th birthday",
        "leap day, 28 February",
        "leap day, 1 March",
        "born tomorrow",
    ],
)
def test_the_tier_of_an_age_changes_on_the_birthday(born: date, day: date, tier: Tier) -> None:
    assert tier_by_age(BirthDate(born), day) == tier
    assert tier_of(account(born), day) == tier


TODAY = date(2026, 3, 14)
TEN_YEARS_OLD = date(2016, 1, 1)


@pytest.mark.requirement("TIER-001")
@pytest.mark.parametrize(
    ("born", "by_age"),
    [
        (date(2018, 3, 14), "starter"),
        (date(2017, 3, 14), "explorer"),
        (date(2015, 3, 14), "explorer"),
        (date(2014, 3, 14), "navigator"),
    ],
    ids=["8 years", "9 years", "11 years", "12 years"],
)
@pytest.mark.parametrize("given", ["starter", "explorer", "navigator", None])
def test_a_given_tier_stands_in_place_of_that_of_the_age(
    born: date, by_age: Tier, given: Tier | None
) -> None:
    assert tier_of(account(born, given), TODAY) == (by_age if given is None else given)


@pytest.mark.requirement("TIER-001")
@pytest.mark.parametrize(
    ("born", "given"),
    [(date(2014, 3, 14), "explorer"), (date(2017, 3, 14), "starter")],
    ids=["12th birthday", "9th birthday"],
)
@pytest.mark.parametrize("day", [date(2026, 3, 13), date(2026, 3, 14)])
def test_a_given_tier_stays_after_a_birthday(born: date, given: Tier, day: date) -> None:
    assert tier_of(account(born, given), day) == given


@pytest.mark.requirement("TIER-001")
@pytest.mark.parametrize("given", ["starter", "explorer", "navigator"])
def test_a_given_tier_holds_without_a_birth_date(given: Tier) -> None:
    assert tier_of(account(None, given), TODAY) == given


@pytest.mark.requirement("TIER-001")
def test_an_account_without_a_birth_date_and_a_given_tier_has_the_highest_one() -> None:
    assert tier_of(account(None), TODAY) == "navigator"


@pytest.mark.requirement("TIER-001")
def test_a_parent_has_the_highest_tier() -> None:
    assert tier_of(account(None, role="parent"), TODAY) == "navigator"
