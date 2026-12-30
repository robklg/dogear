from datetime import date, timedelta
from uuid import uuid4

import pytest

from dogear_adapters.fakes import FixedClock
from dogear_application.accounts import AccountUseCases, SignedIn
from dogear_domain.accounts import Account, Role
from dogear_domain.identifiers import AccountId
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

    clock.advance(timedelta(days=90) - timedelta(seconds=1))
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


async def account_of(accounts: AccountUseCases, name: str, role: Role) -> Account:
    created = await accounts.create(name, role, "open sesame")
    assert isinstance(created, Account)
    return created


@pytest.mark.requirement("ACC-005")
async def test_book_languages_are_stored_in_their_order(accounts: AccountUseCases) -> None:
    result = await signed_in(accounts)

    changed = await accounts.set_book_languages(result.account, result.account.id, ["nl", "EN"])

    assert isinstance(changed, Account)
    assert changed.book_languages == ("nl", "en")
    assert await accounts.signed_in_account(result.token) == changed


@pytest.mark.requirement("ACC-005")
async def test_an_account_has_no_book_languages_until_it_sets_them(
    accounts: AccountUseCases,
) -> None:
    result = await signed_in(accounts)

    assert result.account.book_languages == ()


@pytest.mark.requirement("ACC-005")
@pytest.mark.requirement("DUR-001")
@pytest.mark.parametrize(
    ("codes", "code"),
    [
        ([], "book_languages_empty"),
        (["nl", "nl"], "book_languages_repeated"),
        (["xx"], "language_malformed"),
    ],
)
async def test_refused_book_languages_change_nothing(
    accounts: AccountUseCases, codes: list[str], code: str
) -> None:
    result = await signed_in(accounts)
    _ = await accounts.set_book_languages(result.account, result.account.id, ["fr"])

    refused = await accounts.set_book_languages(result.account, result.account.id, codes)

    assert refused == Rejected(code)
    stored = await accounts.signed_in_account(result.token)
    assert stored is not None
    assert stored.book_languages == ("fr",)


@pytest.mark.requirement("ACC-006")
@pytest.mark.parametrize("target", ["known", "unknown"])
async def test_a_reader_cannot_set_the_languages_of_another_account(
    accounts: AccountUseCases, target: str
) -> None:
    reader = await account_of(accounts, "Reader", "reader")
    other = await account_of(accounts, "Other", "reader")
    target_id = other.id if target == "known" else AccountId(uuid4())

    refused = await accounts.set_book_languages(reader, target_id, ["nl"])

    assert refused == Rejected("not_a_parent")
    again = await accounts.household(await account_of(accounts, "Parent", "parent"))
    assert isinstance(again, tuple)
    assert all(found.book_languages == () for found in again)


@pytest.mark.requirement("ACC-006")
async def test_a_parent_sets_the_languages_of_a_reader(accounts: AccountUseCases) -> None:
    parent = await account_of(accounts, "Parent", "parent")
    _ = await accounts.create("Reader", "reader", "open sesame")
    reader = await accounts.sign_in("Reader", "open sesame")
    assert isinstance(reader, SignedIn)

    changed = await accounts.set_book_languages(parent, reader.account.id, ["fr", "nl"])

    assert isinstance(changed, Account)
    assert changed.id == reader.account.id
    stored = await accounts.signed_in_account(reader.token)
    assert stored is not None
    assert stored.book_languages == ("fr", "nl")


@pytest.mark.requirement("ACC-006")
async def test_a_parent_who_sets_an_unknown_account_is_refused(accounts: AccountUseCases) -> None:
    parent = await account_of(accounts, "Parent", "parent")

    refused = await accounts.set_book_languages(parent, AccountId(uuid4()), ["nl"])

    assert refused == Rejected("account_not_found")


@pytest.mark.requirement("ACC-006")
async def test_a_parent_sets_their_own_languages(accounts: AccountUseCases) -> None:
    parent = await account_of(accounts, "Parent", "parent")

    books = await accounts.set_book_languages(parent, parent.id, ["nl"])
    app = await accounts.set_app_language(parent, parent.id, "nl")

    assert isinstance(books, Account)
    assert books.book_languages == ("nl",)
    assert isinstance(app, Account)
    assert app.app_language == "nl"


@pytest.mark.requirement("ACC-006")
@pytest.mark.parametrize("codes", [["nl"], ["xx"]], ids=["good value", "refused value"])
async def test_a_parent_does_not_set_the_languages_of_another_parent(
    accounts: AccountUseCases, codes: list[str]
) -> None:
    parent = await account_of(accounts, "Parent", "parent")
    other = await account_of(accounts, "Other", "parent")

    refused = await accounts.set_book_languages(parent, other.id, codes)

    assert refused == Rejected("account_not_a_reader")
    household = await accounts.household(parent)
    assert isinstance(household, tuple)
    assert all(found.book_languages == () for found in household)


@pytest.mark.requirement("ACC-008")
@pytest.mark.parametrize(
    ("code", "stored"), [("nl", "nl"), ("en", "en"), ("NL", "nl"), ("fr", "fr")]
)
async def test_the_app_language_of_an_account_is_stored(
    accounts: AccountUseCases, code: str, stored: str
) -> None:
    result = await signed_in(accounts)

    changed = await accounts.set_app_language(result.account, result.account.id, code)

    assert isinstance(changed, Account)
    assert changed.app_language == stored
    assert await accounts.signed_in_account(result.token) == changed


@pytest.mark.requirement("ACC-008")
async def test_an_account_has_no_app_language_until_one_is_set_and_none_clears_it(
    accounts: AccountUseCases,
) -> None:
    result = await signed_in(accounts)
    assert result.account.app_language is None
    _ = await accounts.set_app_language(result.account, result.account.id, "nl")

    changed = await accounts.set_app_language(result.account, result.account.id, None)

    assert isinstance(changed, Account)
    assert changed.app_language is None
    assert await accounts.signed_in_account(result.token) == changed


@pytest.mark.requirement("ACC-008")
@pytest.mark.requirement("DUR-001")
@pytest.mark.parametrize("code", ["sh", "xx", ""], ids=["withdrawn", "unknown", "empty"])
async def test_a_refused_app_language_changes_nothing(accounts: AccountUseCases, code: str) -> None:
    result = await signed_in(accounts)
    _ = await accounts.set_app_language(result.account, result.account.id, "nl")

    refused = await accounts.set_app_language(result.account, result.account.id, code)

    assert refused == Rejected("language_malformed")
    stored = await accounts.signed_in_account(result.token)
    assert stored is not None
    assert stored.app_language == "nl"


@pytest.mark.requirement("ACC-006")
@pytest.mark.parametrize("target", ["known", "unknown"])
async def test_a_reader_cannot_set_the_app_language_of_another_account(
    accounts: AccountUseCases, target: str
) -> None:
    reader = await account_of(accounts, "Reader", "reader")
    other = await account_of(accounts, "Other", "reader")
    target_id = other.id if target == "known" else AccountId(uuid4())

    refused = await accounts.set_app_language(reader, target_id, "nl")

    assert refused == Rejected("not_a_parent")
    household = await accounts.household(await account_of(accounts, "Parent", "parent"))
    assert isinstance(household, tuple)
    assert all(found.app_language is None for found in household)


@pytest.mark.requirement("ACC-006")
async def test_a_parent_sets_the_app_language_of_a_reader(accounts: AccountUseCases) -> None:
    parent = await account_of(accounts, "Parent", "parent")
    reader = await account_of(accounts, "Reader", "reader")

    changed = await accounts.set_app_language(parent, reader.id, "nl")

    assert isinstance(changed, Account)
    assert (changed.id, changed.app_language) == (reader.id, "nl")


@pytest.mark.requirement("ACC-006")
@pytest.mark.parametrize("code", ["nl", "xx", None], ids=["good value", "refused value", "none"])
async def test_a_parent_does_not_set_the_app_language_of_another_parent(
    accounts: AccountUseCases, code: str | None
) -> None:
    parent = await account_of(accounts, "Parent", "parent")
    other = await account_of(accounts, "Other", "parent")
    _ = await accounts.set_app_language(other, other.id, "en")

    refused = await accounts.set_app_language(parent, other.id, code)

    assert refused == Rejected("account_not_a_reader")
    household = await accounts.household(parent)
    assert isinstance(household, tuple)
    assert {found.id: found.app_language for found in household}[other.id] == "en"


@pytest.mark.requirement("ACC-006")
async def test_a_parent_who_sets_the_app_language_of_an_unknown_account_is_refused(
    accounts: AccountUseCases,
) -> None:
    parent = await account_of(accounts, "Parent", "parent")

    refused = await accounts.set_app_language(parent, AccountId(uuid4()), "nl")

    assert refused == Rejected("account_not_found")


@pytest.mark.requirement("ACC-007")
async def test_a_reader_gets_no_household(accounts: AccountUseCases) -> None:
    reader = await account_of(accounts, "Reader", "reader")

    assert await accounts.household(reader) == Rejected("not_a_parent")


@pytest.mark.requirement("ACC-007")
async def test_a_parent_gets_every_account_ordered_by_name(accounts: AccountUseCases) -> None:
    _ = await account_of(accounts, "Zoe", "reader")
    parent = await account_of(accounts, "Ann", "parent")
    mia = await account_of(accounts, "Mia", "reader")
    _ = await accounts.set_book_languages(parent, mia.id, ["nl", "en"])

    household = await accounts.household(parent)

    assert isinstance(household, tuple)
    assert [found.name for found in household] == ["Ann", "Mia", "Zoe"]
    assert [found.book_languages for found in household] == [(), ("nl", "en"), ()]


BORN = date(2017, 3, 14)
# The day of the clock of the tests.
TODAY = date(2026, 3, 14)


@pytest.mark.requirement("TIER-003")
async def test_a_parent_sets_the_birth_date_and_the_tier_of_a_reader(
    accounts: AccountUseCases,
) -> None:
    parent = await account_of(accounts, "Parent", "parent")
    result = await signed_in(accounts)

    changed = await accounts.set_tier(parent, result.account.id, BORN, "navigator")

    assert isinstance(changed, Account)
    assert (changed.birth_date, changed.given_tier) == (BORN, "navigator")
    assert await accounts.signed_in_account(result.token) == changed


@pytest.mark.requirement("TIER-003")
async def test_values_that_are_left_out_are_cleared(accounts: AccountUseCases) -> None:
    parent = await account_of(accounts, "Parent", "parent")
    reader = await account_of(accounts, "Reader", "reader")
    _ = await accounts.set_tier(parent, reader.id, BORN, "navigator")

    changed = await accounts.set_tier(parent, reader.id, None, None)

    assert changed == reader


@pytest.mark.requirement("TIER-001")
async def test_a_parent_gives_a_tier_below_that_of_the_age_and_takes_it_back(
    accounts: AccountUseCases,
) -> None:
    parent = await account_of(accounts, "Parent", "parent")
    reader = await account_of(accounts, "Reader", "reader")

    given = await accounts.set_tier(parent, reader.id, BORN, "starter")
    assert isinstance(given, Account)
    lowered = accounts.tier_of(given)
    cleared = await accounts.set_tier(parent, reader.id, BORN, None)

    assert isinstance(cleared, Account)
    assert (lowered, accounts.tier_of(cleared)) == ("starter", "explorer")


@pytest.mark.requirement("TIER-001")
async def test_a_parent_gives_a_tier_to_a_reader_without_a_birth_date(
    accounts: AccountUseCases,
) -> None:
    parent = await account_of(accounts, "Parent", "parent")
    reader = await account_of(accounts, "Reader", "reader")

    given = await accounts.set_tier(parent, reader.id, None, "explorer")

    assert isinstance(given, Account)
    assert accounts.tier_of(given) == "explorer"


@pytest.mark.requirement("TIER-003")
@pytest.mark.parametrize("target", ["own", "another", "unknown"])
async def test_a_reader_cannot_set_a_tier(accounts: AccountUseCases, target: str) -> None:
    reader = await account_of(accounts, "Reader", "reader")
    other = await account_of(accounts, "Other", "reader")
    ids = {"own": reader.id, "another": other.id, "unknown": AccountId(uuid4())}

    refused = await accounts.set_tier(reader, ids[target], BORN, None)

    assert refused == Rejected("not_a_parent")


@pytest.mark.requirement("TIER-003")
async def test_a_parent_account_takes_no_birth_date(accounts: AccountUseCases) -> None:
    parent = await account_of(accounts, "Parent", "parent")
    other = await account_of(accounts, "Other", "parent")

    assert await accounts.set_tier(parent, parent.id, BORN, None) == Rejected(
        "account_not_a_reader"
    )
    assert await accounts.set_tier(parent, other.id, None, "navigator") == Rejected(
        "account_not_a_reader"
    )


@pytest.mark.requirement("TIER-003")
async def test_a_parent_who_sets_the_tier_of_an_unknown_account_is_refused(
    accounts: AccountUseCases,
) -> None:
    parent = await account_of(accounts, "Parent", "parent")

    refused = await accounts.set_tier(parent, AccountId(uuid4()), BORN, None)

    assert refused == Rejected("account_not_found")


@pytest.mark.requirement("TIER-002")
async def test_a_refused_birth_date_changes_nothing(accounts: AccountUseCases) -> None:
    parent = await account_of(accounts, "Parent", "parent")
    reader = await account_of(accounts, "Reader", "reader")
    _ = await accounts.set_tier(parent, reader.id, BORN, None)

    refused = await accounts.set_tier(parent, reader.id, TODAY + timedelta(days=2), None)

    assert refused == Rejected("birth_date_out_of_range")
    household = await accounts.household(parent)
    assert isinstance(household, tuple)
    assert [found.birth_date for found in household] == [None, BORN]


async def read_back(accounts: AccountUseCases, parent: Account) -> dict[str, Account]:
    household = await accounts.household(parent)
    assert isinstance(household, tuple)
    return {account.name: account for account in household}


@pytest.mark.requirement("ACC-009")
async def test_an_empty_choice_of_goals_changes_nothing(accounts: AccountUseCases) -> None:
    parent = await account_of(accounts, "Parent", "parent")
    chosen = await accounts.set_goals(parent, ["vocabulary"])
    assert isinstance(chosen, Account)

    refused = await accounts.set_goals(chosen, [])

    assert refused == Rejected("goals_empty")
    assert await read_back(accounts, parent) == {"Parent": chosen}


@pytest.mark.requirement("TIER-001")
async def test_the_tier_of_an_account_follows_the_day_of_the_clock(
    accounts: AccountUseCases, clock: FixedClock
) -> None:
    parent = await account_of(accounts, "Parent", "parent")
    reader = await account_of(accounts, "Reader", "reader")
    born = date(2017, 3, 15)
    changed = await accounts.set_tier(parent, reader.id, born, None)
    assert isinstance(changed, Account)

    before = accounts.tier_of(changed)
    clock.advance(timedelta(days=1))

    assert (before, accounts.tier_of(changed)) == ("starter", "explorer")
