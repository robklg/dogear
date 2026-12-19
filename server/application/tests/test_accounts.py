from datetime import timedelta

import pytest

from dogear_adapters.fakes import FixedClock
from dogear_application.accounts import SIGN_IN_LIFETIME, AccountUseCases, SignedIn
from dogear_domain.accounts import Account
from dogear_domain.rejection import Rejected


async def signed_in(accounts: AccountUseCases) -> SignedIn:
    created = await accounts.create("Bookworm", "reader", "open sesame")
    assert isinstance(created, Account)
    result = await accounts.sign_in("Bookworm", "open sesame")
    assert isinstance(result, SignedIn)
    return result


async def test_a_created_account_has_its_name_and_role(accounts: AccountUseCases) -> None:
    account = await accounts.create(" Bookworm ", "reader", "open sesame")

    assert isinstance(account, Account)
    assert (account.name, account.role) == ("Bookworm", "reader")


async def test_a_name_is_taken_whatever_its_case(accounts: AccountUseCases) -> None:
    _ = await accounts.create("Bookworm", "reader", "open sesame")

    second = await accounts.create("bookworm", "parent", "another password")

    assert second == Rejected("account_name_taken")


@pytest.mark.parametrize("password", ["", "   "])
async def test_an_account_needs_a_password(accounts: AccountUseCases, password: str) -> None:
    account = await accounts.create("Bookworm", "reader", password)

    assert account == Rejected("password_blank")


@pytest.mark.requirement("ACC-001")
async def test_the_right_name_and_password_sign_an_account_in(accounts: AccountUseCases) -> None:
    result = await signed_in(accounts)

    assert result.account.name == "Bookworm"
    assert await accounts.signed_in_account(result.token) == result.account


@pytest.mark.requirement("ACC-001")
async def test_the_name_matches_whatever_its_case(accounts: AccountUseCases) -> None:
    _ = await accounts.create("Bookworm", "reader", "open sesame")

    result = await accounts.sign_in(" bookworm ", "open sesame")

    assert isinstance(result, SignedIn)


@pytest.mark.requirement("ACC-001")
@pytest.mark.parametrize(
    ("name", "password"), [("Bookworm", "wrong"), ("Nobody", "open sesame"), ("", "")]
)
async def test_a_wrong_name_and_a_wrong_password_get_the_same_answer(
    accounts: AccountUseCases, name: str, password: str
) -> None:
    _ = await accounts.create("Bookworm", "reader", "open sesame")

    result = await accounts.sign_in(name, password)

    assert result == Rejected("credentials_rejected")


@pytest.mark.requirement("ACC-002")
async def test_a_sign_in_ends_after_its_lifetime(
    accounts: AccountUseCases, clock: FixedClock
) -> None:
    result = await signed_in(accounts)

    clock.advance(SIGN_IN_LIFETIME - timedelta(seconds=1))
    before = await accounts.signed_in_account(result.token)
    clock.advance(timedelta(seconds=1))
    after = await accounts.signed_in_account(result.token)

    assert (before, after) == (result.account, None)


@pytest.mark.requirement("ACC-002")
async def test_a_sign_out_ends_the_sign_in(accounts: AccountUseCases) -> None:
    result = await signed_in(accounts)

    await accounts.sign_out(result.token)

    assert await accounts.signed_in_account(result.token) is None


async def test_an_unknown_token_signs_no_account_in(accounts: AccountUseCases) -> None:
    assert await accounts.signed_in_account("not a token") is None
