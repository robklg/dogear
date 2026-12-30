"""Accounts: the identities with which readers and parents sign in."""

from calendar import isleap
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Final, Literal, NewType, assert_never

from dogear_domain.identifiers import AccountId
from dogear_domain.language import Language
from dogear_domain.rejection import Rejected
from dogear_domain.skills import Skill

NAME_MAX_LENGTH = 50

AccountName = NewType("AccountName", str)
type Role = Literal["reader", "parent"]
# The roles as values. The two functions below fail the type check when this
# tuple and the type differ.
ROLES: Final = ("reader", "parent")
type AccountNameRejection = Literal["account_name_blank", "account_name_too_long"]
type AccountRejection = Literal["not_a_parent", "account_not_found"]
# A named level that decides how a reader is asked and whether a summary can be
# asked, the lowest first.
type Tier = Literal["starter", "explorer", "navigator"]
TIERS: Final[tuple[Tier, ...]] = ("starter", "explorer", "navigator")
OLDEST_AGE = 120
# The colours in which an account sees the app.
type Theme = Literal[
    "light",
    "dark",
    "meadow",
    "deep_sea",
    "strawberry",
    "campfire",
    "treasure_map",
    "northern_lights",
]
# A theme that was sold stays on the list, because a purchase names it.
THEMES: Final[tuple[Theme, ...]] = (
    "light",
    "dark",
    "meadow",
    "deep_sea",
    "strawberry",
    "campfire",
    "treasure_map",
    "northern_lights",
)
# The themes of every account.
FREE_THEMES: Final[tuple[Theme, ...]] = ("light", "dark")
type ThemePurchaseRejection = Literal["theme_owned", "theme_not_for_sale", "balance_too_low"]
type ThemeRejection = Literal["theme_not_owned"]

BirthDate = NewType("BirthDate", date)
type BirthDateRejection = Literal["birth_date_out_of_range"]
# Why an account cannot be changed where only that of a reader can.
type ReaderRejection = AccountRejection | Literal["account_not_a_reader"]


def role_named(name: str) -> Role | None:
    return next((role for role in ROLES if role == name), None)


def listed_role(role: Role) -> Role:
    if role in ROLES:
        return role
    assert_never(role)


@dataclass(frozen=True, slots=True)
class Account:
    id: AccountId
    name: AccountName
    role: Role
    book_languages: tuple[Language, ...] = ()
    birth_date: BirthDate | None = None
    # A tier that a parent gave. It stands in place of the tier of the age.
    given_tier: Tier | None = None
    # The language of the app for this account. Without one, the browser decides.
    app_language: Language | None = None
    # The skills that the account chose to improve. Empty until it chooses.
    goals: tuple[Skill, ...] = ()
    # Without one, each device decides.
    theme: Theme | None = None


@dataclass(frozen=True, slots=True)
class ThemePurchase:
    """The fact that an account bought a theme, with the price in points that it paid."""

    account: AccountId
    theme: Theme
    price: int
    bought_at: datetime


def may_manage(principal: Account, account: Account) -> bool:
    """An account manages itself, and a parent manages the accounts of the readers."""
    return principal.id == account.id or (principal.role == "parent" and account.role == "reader")


def sees_every_cover(account: Account) -> bool:
    """A parent knows by its cover which book a reader reads. The book is the reader's."""
    return account.role == "parent"


def may_set_tier(principal: Account) -> bool:
    """A reader sets no tier, also not their own."""
    return principal.role == "parent"


def takes_a_tier(account: Account) -> bool:
    return account.role == "reader"


def tier_named(name: str) -> Tier | None:
    return next((tier for tier in TIERS if tier == name), None)


def theme_named(name: str) -> Theme | None:
    return next((theme for theme in THEMES if theme == name), None)


def parse_birth_date(born: date, today: date) -> BirthDate | Rejected[BirthDateRejection]:
    """Tomorrow is allowed, for the time zones that are ahead of the core server."""
    if born > today + timedelta(days=1) or born < _years_before(today, OLDEST_AGE):
        return Rejected("birth_date_out_of_range")
    return BirthDate(born)


def _years_before(day: date, years: int) -> date:
    """The same day of an earlier year, and 1 March for 29 February where that year lacks it."""
    year = day.year - years
    if (day.month, day.day) == (2, 29) and not isleap(year):
        return date(year, 3, 1)
    return day.replace(year=year)


def parse_account_name(text: str) -> AccountName | Rejected[AccountNameRejection]:
    name = text.strip()
    if not name:
        return Rejected("account_name_blank")
    if len(name) > NAME_MAX_LENGTH:
        return Rejected("account_name_too_long")
    return AccountName(name)
