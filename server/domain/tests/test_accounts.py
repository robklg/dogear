import pytest

from dogear_domain.accounts import (
    NAME_MAX_LENGTH,
    ROLES,
    AccountName,
    Role,
    listed_role,
    parse_account_name,
    role_named,
)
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
