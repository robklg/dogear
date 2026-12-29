from datetime import UTC, date, datetime
from uuid import uuid4

import pytest

from dogear_domain.accounts import (
    FREE_THEMES,
    NAME_MAX_LENGTH,
    ROLES,
    THEMES,
    TIERS,
    Account,
    AccountName,
    BirthDate,
    Role,
    Theme,
    ThemePurchase,
    Tier,
    listed_role,
    may_manage,
    may_set_tier,
    parse_account_name,
    parse_birth_date,
    role_named,
    sees_every_cover,
    takes_a_tier,
    theme_named,
    tier_named,
)
from dogear_domain.identifiers import AccountId
from dogear_domain.rejection import Rejected


@pytest.mark.parametrize("role", ROLES)
def test_a_role_is_found_by_its_name(role: Role) -> None:
    assert role_named(role) == role


@pytest.mark.parametrize("role", ROLES)
def test_every_role_is_listed(role: Role) -> None:
    assert listed_role(role) == role


def test_an_unknown_name_names_no_role() -> None:
    assert role_named("teacher") is None


def test_an_account_name_keeps_its_text_without_the_surrounding_whitespace() -> None:
    name = parse_account_name("  Bookworm ")

    assert name == AccountName("Bookworm")


@pytest.mark.parametrize("text", ["", "   "])
def test_a_blank_account_name_is_refused(text: str) -> None:
    name = parse_account_name(text)

    assert name == Rejected("account_name_blank")


def test_an_account_name_longer_than_the_maximum_is_refused() -> None:
    name = parse_account_name("a" * (NAME_MAX_LENGTH + 1))

    assert name == Rejected("account_name_too_long")


def account_of(role: Role) -> Account:
    return Account(id=AccountId(uuid4()), name=AccountName("Someone"), role=role)


@pytest.mark.requirement("ACC-006")
@pytest.mark.parametrize("role", ROLES)
def test_an_account_manages_itself(role: Role) -> None:
    account = account_of(role)

    assert may_manage(account, account)


@pytest.mark.requirement("ACC-006")
@pytest.mark.parametrize("role", ROLES)
def test_a_reader_manages_no_other_account(role: Role) -> None:
    assert not may_manage(account_of("reader"), account_of(role))


@pytest.mark.requirement("ACC-006")
def test_a_parent_manages_every_reader_and_no_other_parent() -> None:
    parent = account_of("parent")

    assert may_manage(parent, account_of("reader"))
    assert not may_manage(parent, account_of("parent"))


@pytest.mark.requirement("BOOK-016")
@pytest.mark.parametrize(("role", "sees"), [("parent", True), ("reader", False)])
def test_only_a_parent_sees_the_cover_of_every_book(role: Role, *, sees: bool) -> None:
    assert sees_every_cover(account_of(role)) is sees


TODAY = date(2026, 3, 14)


@pytest.mark.requirement("TIER-002")
@pytest.mark.parametrize(
    "born", [TODAY, date(2026, 3, 15), date(1906, 3, 14)], ids=["today", "tomorrow", "120 years"]
)
def test_a_birth_date_within_its_bounds_is_kept(born: date) -> None:
    assert parse_birth_date(born, TODAY) == BirthDate(born)


@pytest.mark.requirement("TIER-002")
@pytest.mark.parametrize(
    "born", [date(2026, 3, 16), date(1906, 3, 13)], ids=["after tomorrow", "over 120 years"]
)
def test_a_birth_date_outside_its_bounds_is_refused(born: date) -> None:
    assert parse_birth_date(born, TODAY) == Rejected("birth_date_out_of_range")


@pytest.mark.requirement("TIER-002")
def test_the_bounds_hold_on_a_leap_day() -> None:
    leap_day = date(2020, 2, 29)

    assert parse_birth_date(date(1900, 3, 1), leap_day) == BirthDate(date(1900, 3, 1))
    assert parse_birth_date(date(1900, 2, 28), leap_day) == Rejected("birth_date_out_of_range")


@pytest.mark.requirement("TIER-003")
@pytest.mark.parametrize(("role", "may"), [("parent", True), ("reader", False)])
def test_only_a_parent_sets_a_tier(role: Role, *, may: bool) -> None:
    assert may_set_tier(account_of(role)) is may


@pytest.mark.requirement("TIER-003")
@pytest.mark.parametrize(("role", "has"), [("reader", True), ("parent", False)])
def test_only_a_reader_takes_a_tier(role: Role, *, has: bool) -> None:
    assert takes_a_tier(account_of(role)) is has


@pytest.mark.parametrize("tier", TIERS)
def test_a_tier_is_found_by_its_name(tier: Tier) -> None:
    assert tier_named(tier) == tier


def test_an_unknown_name_names_no_tier() -> None:
    assert tier_named("expert") is None


@pytest.mark.requirement("ACC-011")
@pytest.mark.parametrize("theme", THEMES)
def test_a_theme_is_found_by_its_name(theme: Theme) -> None:
    assert theme_named(theme) == theme


@pytest.mark.requirement("ACC-011")
def test_an_unknown_name_names_no_theme() -> None:
    assert theme_named("sepia") is None


@pytest.mark.requirement("ACC-011")
def test_the_themes_are_light_dark_and_six_further_ones() -> None:
    assert THEMES == (
        "light",
        "dark",
        "meadow",
        "deep_sea",
        "strawberry",
        "campfire",
        "treasure_map",
        "northern_lights",
    )
    assert FREE_THEMES == ("light", "dark")


@pytest.mark.requirement("THEME-001")
def test_a_purchase_holds_the_price_that_was_paid_and_its_moment() -> None:
    moment = datetime(2026, 3, 14, 17, 0, tzinfo=UTC)
    account = AccountId(uuid4())

    purchase = ThemePurchase(account, "meadow", 700, moment)

    assert (purchase.account, purchase.theme) == (account, "meadow")
    assert (purchase.price, purchase.bought_at) == (700, moment)
