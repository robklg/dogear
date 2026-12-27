"""The further themes: what each takes, who owns it and when a purchase is refused."""

from datetime import UTC, date, datetime, timedelta
from uuid import UUID

import pytest

from dogear_derived.streak import longest_streak
from dogear_derived.themes import (
    FURTHER_THEMES,
    Reached,
    books_finished,
    entry_of,
    is_owned,
    purchase_refusal,
)
from dogear_domain.accounts import FREE_THEMES, THEMES, Theme
from dogear_domain.identifiers import AccountId, BookId
from dogear_domain.reading import FinishedBook

NOTHING = Reached(longest_streak=0, finished_books=0, met_challenges=0)
ALL = Reached(longest_streak=30, finished_books=5, met_challenges=5)
FOR_SALE: tuple[Theme, ...] = ("meadow", "deep_sea", "strawberry")
TO_EARN: tuple[Theme, ...] = ("campfire", "treasure_map", "northern_lights")


def march(day: int) -> date:
    return date(2026, 3, 1) + timedelta(days=day - 1)


def finished(book: int, on: int = 1) -> FinishedBook:
    at = datetime(2026, 3, on, tzinfo=UTC)
    return FinishedBook(reader=AccountId(UUID(int=1)), book=BookId(UUID(int=book)), finished_at=at)


@pytest.mark.requirement("THEME-002")
@pytest.mark.parametrize("theme", FREE_THEMES)
def test_light_and_dark_are_owned_with_nothing(theme: Theme) -> None:
    assert is_owned(theme, set(), NOTHING)


@pytest.mark.requirement("THEME-002")
@pytest.mark.parametrize("theme", FOR_SALE)
def test_a_theme_for_sale_is_owned_once_bought_and_not_by_reading(theme: Theme) -> None:
    assert not is_owned(theme, set(), ALL)
    assert is_owned(theme, {theme}, NOTHING)


@pytest.mark.requirement("THEME-002")
@pytest.mark.parametrize("theme", TO_EARN)
def test_an_earned_theme_is_not_owned_by_a_purchase_of_another(theme: Theme) -> None:
    assert not is_owned(theme, set(FOR_SALE), NOTHING)
    assert is_owned(theme, set(), ALL)


@pytest.mark.requirement("THEME-002")
def test_every_theme_is_free_or_an_entry_of_the_list_exactly_once() -> None:
    listed = [*FREE_THEMES, *(entry.theme for entry in FURTHER_THEMES)]

    assert sorted(listed) == sorted(THEMES)
    assert [entry.theme for entry in FURTHER_THEMES] == [*FOR_SALE, *TO_EARN]
    assert all(entry_of(theme) is None for theme in FREE_THEMES)


@pytest.mark.requirement("THEME-002")
def test_an_entry_has_a_price_or_a_condition_and_never_both() -> None:
    assert all((entry.price is None) != (entry.condition is None) for entry in FURTHER_THEMES)


@pytest.mark.requirement("THEME-003")
@pytest.mark.parametrize(
    ("theme", "short", "enough"),
    [
        ("campfire", Reached(29, 99, 99), Reached(30, 0, 0)),
        ("treasure_map", Reached(99, 4, 99), Reached(0, 5, 0)),
        ("northern_lights", Reached(99, 99, 4), Reached(0, 0, 5)),
    ],
)
def test_a_condition_is_met_from_its_bound_on(
    theme: Theme, short: Reached, enough: Reached
) -> None:
    assert not is_owned(theme, set(), short)
    assert is_owned(theme, set(), enough)


@pytest.mark.requirement("THEME-003")
def test_a_streak_of_30_days_that_broke_counts() -> None:
    days = [*(march(number) for number in range(1, 31)), march(40)]

    assert is_owned("campfire", set(), Reached(longest_streak(days), 0, 0))


@pytest.mark.requirement("THEME-003")
def test_two_streaks_of_15_days_do_not_count() -> None:
    days = [march(number) for number in [*range(1, 16), *range(17, 32)]]

    assert not is_owned("campfire", set(), Reached(longest_streak(days), 0, 0))


@pytest.mark.requirement("THEME-003")
def test_a_book_that_is_finished_twice_counts_once() -> None:
    assert books_finished([finished(1), finished(1, on=2), finished(2)]) == 2
    assert books_finished([]) == 0


@pytest.mark.requirement("THEME-004")
def test_the_prices_are_two_four_and_six_weeks_of_reading() -> None:
    assert [entry.price for entry in FURTHER_THEMES] == [700, 1400, 2100, None, None, None]


@pytest.mark.requirement("THEME-006")
@pytest.mark.parametrize(
    ("balance", "refusal"), [(699, "balance_too_low"), (700, None), (701, None)]
)
def test_a_purchase_needs_the_price_in_the_balance(balance: int, refusal: str | None) -> None:
    assert purchase_refusal("meadow", 700, set(), NOTHING, balance) == refusal


@pytest.mark.requirement("THEME-006")
@pytest.mark.parametrize(
    ("theme", "price", "bought", "refusal"),
    [
        ("meadow", 600, set[Theme](), "theme_not_for_sale"),
        ("meadow", 800, set[Theme](), "theme_not_for_sale"),
        ("campfire", 700, set[Theme](), "theme_not_for_sale"),
        ("meadow", 600, {"meadow"}, "theme_owned"),
        ("dark", 700, set[Theme](), "theme_owned"),
    ],
    ids=["a lower price", "a higher price", "a theme to earn", "bought", "free"],
)
def test_owned_is_refused_before_not_for_sale_and_that_before_the_balance(
    theme: Theme, price: int, bought: set[Theme], refusal: str
) -> None:
    assert purchase_refusal(theme, price, bought, NOTHING, 0) == refusal


@pytest.mark.requirement("THEME-006")
def test_an_earned_theme_that_is_met_is_owned() -> None:
    assert purchase_refusal("campfire", 700, set(), ALL, 0) == "theme_owned"
