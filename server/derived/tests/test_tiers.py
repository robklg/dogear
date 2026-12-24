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
    ("given", "tier"),
    [
        ("navigator", "navigator"),
        ("explorer", "explorer"),
        ("starter", "explorer"),
        (None, "explorer"),
    ],
)
def test_a_given_tier_only_raises(given: Tier | None, tier: Tier) -> None:
    assert tier_of(account(TEN_YEARS_OLD, given), TODAY) == tier


@pytest.mark.requirement("TIER-001")
def test_a_given_tier_ends_where_the_age_reaches_it() -> None:
    reader = account(TEN_YEARS_OLD, "explorer")

    assert tier_of(reader, date(2028, 1, 1)) == "navigator"


@pytest.mark.requirement("TIER-001")
@pytest.mark.parametrize("given", [None, "starter"])
def test_an_account_without_a_birth_date_has_the_highest_tier(given: Tier | None) -> None:
    assert tier_of(account(None, given), TODAY) == "navigator"


@pytest.mark.requirement("TIER-001")
def test_a_parent_has_the_highest_tier() -> None:
    assert tier_of(account(None, role="parent"), TODAY) == "navigator"
