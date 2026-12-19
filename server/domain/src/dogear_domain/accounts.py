"""Accounts: the identities with which readers and parents sign in."""

from dataclasses import dataclass
from typing import Literal, NewType

from dogear_domain.identifiers import AccountId
from dogear_domain.rejection import Rejected

NAME_MAX_LENGTH = 50

AccountName = NewType("AccountName", str)
type Role = Literal["reader", "parent"]
type AccountNameRejection = Literal["account_name_blank", "account_name_too_long"]


@dataclass(frozen=True, slots=True)
class Account:
    id: AccountId
    name: AccountName
    role: Role


def parse_account_name(text: str) -> AccountName | Rejected[AccountNameRejection]:
    name = text.strip()
    if not name:
        return Rejected("account_name_blank")
    if len(name) > NAME_MAX_LENGTH:
        return Rejected("account_name_too_long")
    return AccountName(name)
