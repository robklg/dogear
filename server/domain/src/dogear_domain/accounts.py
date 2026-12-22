"""Accounts: the identities with which readers and parents sign in."""

from dataclasses import dataclass
from typing import Final, Literal, NewType, assert_never

from dogear_domain.identifiers import AccountId
from dogear_domain.language import Language
from dogear_domain.rejection import Rejected

NAME_MAX_LENGTH = 50

AccountName = NewType("AccountName", str)
type Role = Literal["reader", "parent"]
# The roles as values. The two functions below fail the type check when this
# tuple and the type differ.
ROLES: Final = ("reader", "parent")
type AccountNameRejection = Literal["account_name_blank", "account_name_too_long"]
type AccountRejection = Literal["not_a_parent", "account_not_found"]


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


def may_manage(principal: Account, account: AccountId) -> bool:
    """An account manages itself, and a parent manages every account of the household."""
    return principal.id == account or principal.role == "parent"


def parse_account_name(text: str) -> AccountName | Rejected[AccountNameRejection]:
    name = text.strip()
    if not name:
        return Rejected("account_name_blank")
    if len(name) > NAME_MAX_LENGTH:
        return Rejected("account_name_too_long")
    return AccountName(name)
