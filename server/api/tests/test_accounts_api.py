from collections.abc import AsyncGenerator
from datetime import date
from uuid import uuid4

import httpx
import pytest

from dogear_api import models
from dogear_api.composition import Wiring, build_app
from dogear_domain.accounts import Account, Role

CREDENTIALS = {"name": "Bookworm", "password": "open sesame"}


def problem(response: httpx.Response) -> str:
    return models.Problem.model_validate_json(response.content).code


async def test_a_sign_in_returns_the_account(wiring: Wiring, client: httpx.AsyncClient) -> None:
    _ = await wiring.accounts.create("Bookworm", "reader", "open sesame")

    response = await client.post("/sign-in", json=CREDENTIALS)

    account = models.Account.model_validate_json(response.content)
    assert response.status_code == httpx.codes.OK
    assert (account.name, account.role) == ("Bookworm", "reader")


@pytest.mark.requirement("ACC-004")
async def test_the_sign_in_cookie_is_out_of_reach_of_scripts_and_other_sites(
    wiring: Wiring, client: httpx.AsyncClient
) -> None:
    _ = await wiring.accounts.create("Bookworm", "reader", "open sesame")

    response = await client.post("/sign-in", json=CREDENTIALS)

    attributes = response.headers["set-cookie"].split("; ")
    assert attributes[0].startswith("dogear_sign_in=")
    assert {"HttpOnly", "Secure", "SameSite=Strict", "Path=/api"} <= set(attributes)


async def test_a_local_instance_can_serve_the_cookie_without_tls(wiring: Wiring) -> None:
    _ = await wiring.accounts.create("Bookworm", "reader", "open sesame")
    transport = httpx.ASGITransport(app=build_app(wiring, secure_cookie=False))
    async with httpx.AsyncClient(transport=transport, base_url="http://localhost/api") as client:
        response = await client.post("/sign-in", json=CREDENTIALS)
        account = await client.get("/account")

    assert "Secure" not in response.headers["set-cookie"].split("; ")
    assert account.status_code == httpx.codes.OK


async def test_the_signed_in_account_is_returned(reader: httpx.AsyncClient) -> None:
    response = await reader.get("/account")

    assert response.status_code == httpx.codes.OK
    assert models.Account.model_validate_json(response.content).name == "Bookworm"


@pytest.mark.requirement("ACC-001")
async def test_wrong_credentials_are_refused(wiring: Wiring, client: httpx.AsyncClient) -> None:
    _ = await wiring.accounts.create("Bookworm", "reader", "open sesame")

    response = await client.post("/sign-in", json={"name": "Bookworm", "password": "wrong"})

    assert response.status_code == httpx.codes.UNAUTHORIZED
    assert problem(response) == "credentials_rejected"
    assert "set-cookie" not in response.headers


@pytest.mark.requirement("API-001")
async def test_a_sign_in_that_is_not_known_is_refused_with_a_code(
    client: httpx.AsyncClient,
) -> None:
    client.cookies.set("dogear_sign_in", "made up")

    response = await client.get("/account")

    assert response.status_code == httpx.codes.UNAUTHORIZED
    assert problem(response) == "not_signed_in"


@pytest.mark.requirement("API-001")
@pytest.mark.parametrize("body", [{}, {"name": "Bookworm"}, {"name": 1, "password": 2}, []])
async def test_a_malformed_request_is_refused_with_a_code(
    client: httpx.AsyncClient, body: object
) -> None:
    response = await client.post("/sign-in", json=body)

    assert response.status_code == httpx.codes.UNPROCESSABLE_ENTITY
    assert problem(response) == "request_malformed"


@pytest.mark.requirement("API-001")
@pytest.mark.parametrize("name", ["\x00", "Book\x00worm", "\\\x00"])
async def test_text_with_a_null_character_is_refused_as_malformed(
    client: httpx.AsyncClient, name: str
) -> None:
    response = await client.post("/sign-in", json={"name": name, "password": "open sesame"})

    assert response.status_code == httpx.codes.UNPROCESSABLE_ENTITY
    assert problem(response) == "request_malformed"


async def test_text_that_spells_out_the_escape_of_a_null_character_is_read_as_text(
    client: httpx.AsyncClient,
) -> None:
    response = await client.post("/sign-in", json={"name": "\\u0000", "password": "open sesame"})

    assert response.status_code == httpx.codes.UNAUTHORIZED
    assert problem(response) == "credentials_rejected"


@pytest.mark.requirement("ACC-002")
async def test_a_sign_out_ends_the_sign_in(reader: httpx.AsyncClient) -> None:
    token = reader.cookies["dogear_sign_in"]

    response = await reader.post("/sign-out")
    cookie_is_removed = "dogear_sign_in" not in reader.cookies
    reader.cookies.set("dogear_sign_in", token)
    again = await reader.get("/account")

    assert response.status_code == httpx.codes.NO_CONTENT
    assert cookie_is_removed
    assert again.status_code == httpx.codes.UNAUTHORIZED


async def test_a_sign_out_without_a_sign_in_changes_nothing(client: httpx.AsyncClient) -> None:
    response = await client.post("/sign-out")

    assert response.status_code == httpx.codes.NO_CONTENT


async def account_id(client: httpx.AsyncClient) -> str:
    return str(models.Account.model_validate_json((await client.get("/account")).content).id)


@pytest.fixture
async def parent(wiring: Wiring) -> AsyncGenerator[httpx.AsyncClient]:
    """A second client, on which a parent is signed in."""
    _ = await wiring.accounts.create("Parent", "parent", "open sesame")
    transport = httpx.ASGITransport(app=build_app(wiring))
    async with httpx.AsyncClient(transport=transport, base_url="https://dogear.test/api") as other:
        response = await other.post("/sign-in", json={"name": "Parent", "password": "open sesame"})
        assert response.status_code == httpx.codes.OK
        yield other


@pytest.mark.requirement("ACC-005")
async def test_book_languages_are_set_and_returned(reader: httpx.AsyncClient) -> None:
    own = await account_id(reader)
    before = await reader.get("/account")
    response = await reader.put(
        f"/accounts/{own}/book-languages", json={"bookLanguages": ["nl", "en"]}
    )
    after = await reader.get("/account")

    assert models.Account.model_validate_json(before.content).bookLanguages == []
    assert response.status_code == httpx.codes.OK
    assert models.Account.model_validate_json(response.content).bookLanguages == ["nl", "en"]
    assert models.Account.model_validate_json(after.content).bookLanguages == ["nl", "en"]


@pytest.mark.requirement("ACC-005")
@pytest.mark.parametrize(
    ("languages", "code"),
    [
        (["xx"], "language_malformed"),
        (["dut"], "language_malformed"),
        ([], "book_languages_empty"),
        (["nl", "nl"], "book_languages_repeated"),
    ],
)
async def test_refused_book_languages_get_a_code(
    reader: httpx.AsyncClient, languages: list[str], code: str
) -> None:
    own = await account_id(reader)

    response = await reader.put(
        f"/accounts/{own}/book-languages", json={"bookLanguages": languages}
    )

    assert response.status_code == httpx.codes.UNPROCESSABLE_ENTITY
    assert problem(response) == code


@pytest.mark.requirement("ACC-005")
async def test_book_languages_need_a_sign_in(client: httpx.AsyncClient) -> None:
    response = await client.put(
        f"/accounts/{uuid4()}/book-languages", json={"bookLanguages": ["nl"]}
    )

    assert response.status_code == httpx.codes.UNAUTHORIZED


@pytest.mark.requirement("ACC-006")
async def test_a_reader_cannot_set_the_languages_of_another_account(
    reader: httpx.AsyncClient, parent: httpx.AsyncClient
) -> None:
    other = await account_id(parent)

    response = await reader.put(f"/accounts/{other}/book-languages", json={"bookLanguages": ["nl"]})

    assert response.status_code == httpx.codes.FORBIDDEN
    assert problem(response) == "not_a_parent"


@pytest.mark.requirement("ACC-006")
async def test_a_parent_sets_the_languages_of_a_reader(
    reader: httpx.AsyncClient, parent: httpx.AsyncClient
) -> None:
    target = await account_id(reader)

    response = await parent.put(
        f"/accounts/{target}/book-languages", json={"bookLanguages": ["fr"]}
    )
    stored = await reader.get("/account")

    assert response.status_code == httpx.codes.OK
    assert models.Account.model_validate_json(stored.content).bookLanguages == ["fr"]


@pytest.mark.requirement("ACC-006")
async def test_a_parent_who_names_an_unknown_account_gets_not_found(
    parent: httpx.AsyncClient,
) -> None:
    response = await parent.put(
        f"/accounts/{uuid4()}/book-languages", json={"bookLanguages": ["nl"]}
    )

    assert response.status_code == httpx.codes.NOT_FOUND
    assert problem(response) == "account_not_found"


@pytest.mark.requirement("ACC-006")
@pytest.mark.parametrize(
    ("path", "body"),
    [("book-languages", {"bookLanguages": ["nl"]}), ("app-language", {"appLanguage": "nl"})],
)
async def test_a_parent_changes_no_language_of_another_parent(
    wiring: Wiring, parent: httpx.AsyncClient, path: str, body: dict[str, object]
) -> None:
    other = await account_id_of(wiring, "Other", "parent")

    response = await parent.put(f"/accounts/{other}/{path}", json=body)

    assert (response.status_code, problem(response)) == (422, "account_not_a_reader")


@pytest.mark.requirement("ACC-007")
async def test_a_reader_cannot_list_the_household(reader: httpx.AsyncClient) -> None:
    response = await reader.get("/accounts")

    assert response.status_code == httpx.codes.FORBIDDEN
    assert problem(response) == "not_a_parent"


@pytest.mark.requirement("ACC-007")
async def test_a_parent_lists_every_account_with_its_languages(
    reader: httpx.AsyncClient, parent: httpx.AsyncClient
) -> None:
    _ = await reader.put(
        f"/accounts/{await account_id(reader)}/book-languages", json={"bookLanguages": ["nl", "en"]}
    )

    response = await parent.get("/accounts")

    assert response.status_code == httpx.codes.OK
    listed = models.AccountList.model_validate_json(response.content).accounts
    assert [(found.name, found.bookLanguages) for found in listed] == [
        ("Bookworm", ["nl", "en"]),
        ("Parent", []),
    ]


@pytest.mark.requirement("ACC-007")
async def test_the_household_needs_a_sign_in(client: httpx.AsyncClient) -> None:
    assert (await client.get("/accounts")).status_code == httpx.codes.UNAUTHORIZED


PARENT_CREDENTIALS = {"name": "Parent", "password": "open sesame"}
SETTINGS = {"birthDate": "2017-03-14", "givenTier": "navigator"}


async def account_id_of(wiring: Wiring, name: str, role: Role) -> str:
    created = await wiring.accounts.create(name, role, "open sesame")
    assert isinstance(created, Account)
    return str(created.id)


async def signed_in_as_parent(wiring: Wiring, client: httpx.AsyncClient) -> None:
    _ = await account_id_of(wiring, "Parent", "parent")
    assert (await client.post("/sign-in", json=PARENT_CREDENTIALS)).status_code == httpx.codes.OK


@pytest.mark.requirement("TIER-004")
async def test_a_parent_gets_the_birth_date_and_the_given_tier_of_a_reader(
    wiring: Wiring, client: httpx.AsyncClient
) -> None:
    reader_id = await account_id_of(wiring, "Bookworm", "reader")
    await signed_in_as_parent(wiring, client)

    response = await client.put(f"/accounts/{reader_id}/tier", json=SETTINGS)
    listed = await client.get("/accounts")

    changed = models.Account.model_validate_json(response.content)
    assert response.status_code == httpx.codes.OK
    assert changed.birthDate == date(2017, 3, 14)
    assert changed.givenTier == models.Tier("navigator")
    assert changed.tierByAge == models.Tier("explorer")
    assert changed.tier.root == "navigator"
    accounts = models.AccountList.model_validate_json(listed.content).accounts
    assert [found for found in accounts if found.name == "Bookworm"] == [changed]


@pytest.mark.requirement("TIER-001")
@pytest.mark.requirement("TIER-004")
@pytest.mark.parametrize(
    ("body", "tier"),
    [
        ({"birthDate": "2010-03-14", "givenTier": "starter"}, "starter"),
        ({"givenTier": "explorer"}, "explorer"),
        ({"birthDate": "2017-03-14"}, "explorer"),
    ],
    ids=["below the age", "without a birth date", "cleared"],
)
async def test_the_tier_of_a_reader_is_the_given_one_else_that_of_the_age(
    wiring: Wiring, client: httpx.AsyncClient, body: dict[str, str], tier: str
) -> None:
    reader_id = await account_id_of(wiring, "Bookworm", "reader")
    await signed_in_as_parent(wiring, client)
    _ = await client.put(f"/accounts/{reader_id}/tier", json=SETTINGS)

    response = await client.put(f"/accounts/{reader_id}/tier", json=body)

    changed = models.Account.model_validate_json(response.content)
    assert (response.status_code, changed.tier.root) == (httpx.codes.OK, tier)
    assert ("givenTier" in response.json()) == ("givenTier" in body)


@pytest.mark.requirement("TIER-004")
async def test_a_reader_gets_the_tier_and_never_the_birth_date(
    wiring: Wiring, client: httpx.AsyncClient
) -> None:
    reader_id = await account_id_of(wiring, "Bookworm", "reader")
    await signed_in_as_parent(wiring, client)
    _ = await client.put(f"/accounts/{reader_id}/tier", json={"birthDate": "2017-03-14"})

    sign_in = await client.post("/sign-in", json=CREDENTIALS)
    own = await client.get("/account")
    changed = await client.put(
        f"/accounts/{reader_id}/book-languages", json={"bookLanguages": ["nl"]}
    )

    for response in (sign_in, own, changed):
        assert response.status_code == httpx.codes.OK
        account = models.Account.model_validate_json(response.content)
        assert account.tier.root == "explorer"
        assert "birthDate" not in response.json()
        assert "givenTier" not in response.json()
        assert "tierByAge" not in response.json()


@pytest.mark.requirement("TIER-001")
async def test_an_account_without_a_birth_date_has_the_highest_tier(
    reader: httpx.AsyncClient,
) -> None:
    response = await reader.get("/account")

    assert models.Account.model_validate_json(response.content).tier.root == "navigator"


@pytest.mark.requirement("API-001")
@pytest.mark.parametrize(
    "body",
    [
        {"birthDate": None},
        {"givenTier": None},
        {"birthDate": 0},
        {"birthDate": "0"},
        {"birthDate": "2017-03-14T00:00:00Z"},
    ],
)
async def test_a_tier_setting_of_another_type_is_malformed(
    wiring: Wiring, client: httpx.AsyncClient, body: dict[str, object]
) -> None:
    reader_id = await account_id_of(wiring, "Bookworm", "reader")
    await signed_in_as_parent(wiring, client)

    response = await client.put(f"/accounts/{reader_id}/tier", json=body)

    assert (response.status_code, problem(response)) == (422, "request_malformed")


@pytest.mark.requirement("TIER-003")
@pytest.mark.requirement("API-001")
@pytest.mark.parametrize(
    ("who", "body", "refusal"),
    [
        (("reader", "reader"), SETTINGS, (403, "not_a_parent")),
        (("reader", "unknown"), SETTINGS, (403, "not_a_parent")),
        (("parent", "parent"), SETTINGS, (422, "account_not_a_reader")),
        (("parent", "unknown"), SETTINGS, (404, "account_not_found")),
        (("parent", "reader"), {"birthDate": "2999-01-01"}, (422, "birth_date_out_of_range")),
        (("parent", "reader"), {"givenTier": "expert"}, (422, "request_malformed")),
        ((None, "reader"), SETTINGS, (401, "not_signed_in")),
    ],
    ids=[
        "a reader themselves",
        "a reader, unknown account",
        "a parent for a parent",
        "unknown account",
        "out of range",
        "unknown tier",
        "not signed in",
    ],
)
async def test_a_tier_that_cannot_be_set_is_refused_with_a_code(
    wiring: Wiring,
    client: httpx.AsyncClient,
    who: tuple[str | None, str],
    body: dict[str, str],
    refusal: tuple[int, str],
) -> None:
    role, target = who
    ids = {
        "reader": await account_id_of(wiring, "Bookworm", "reader"),
        "parent": await account_id_of(wiring, "Parent", "parent"),
        "unknown": str(uuid4()),
    }
    if role is not None:
        credentials = CREDENTIALS if role == "reader" else PARENT_CREDENTIALS
        _ = await client.post("/sign-in", json=credentials)

    response = await client.put(f"/accounts/{ids[target]}/tier", json=body)

    assert (response.status_code, problem(response)) == refusal


@pytest.mark.requirement("ACC-008")
async def test_the_app_language_is_set_returned_and_cleared(reader: httpx.AsyncClient) -> None:
    own = await account_id(reader)
    before = await reader.get("/account")
    response = await reader.put(f"/accounts/{own}/app-language", json={"appLanguage": "NL"})
    after = await reader.get("/account")
    cleared = await reader.put(f"/accounts/{own}/app-language", json={})

    assert response.status_code == httpx.codes.OK
    assert models.Account.model_validate_json(response.content).appLanguage == "nl"
    assert models.Account.model_validate_json(after.content).appLanguage == "nl"
    assert "appLanguage" not in before.text
    assert "appLanguage" not in cleared.text


@pytest.mark.requirement("ACC-008")
@pytest.mark.requirement("API-001")
@pytest.mark.parametrize(
    ("body", "code"),
    [
        ({"appLanguage": "xx"}, "language_malformed"),
        ({"appLanguage": ""}, "language_malformed"),
        ({"appLanguage": None}, "request_malformed"),
        ({"appLanguage": 7}, "request_malformed"),
        ({"language": "nl"}, "request_malformed"),
    ],
    ids=["unknown code", "empty", "null", "a number", "another name"],
)
async def test_an_app_language_that_cannot_be_set_is_refused_with_a_code(
    reader: httpx.AsyncClient, body: dict[str, object], code: str
) -> None:
    own = await account_id(reader)
    _ = await reader.put(f"/accounts/{own}/app-language", json={"appLanguage": "nl"})

    response = await reader.put(f"/accounts/{own}/app-language", json=body)

    assert (response.status_code, problem(response)) == (422, code)
    stored = models.Account.model_validate_json((await reader.get("/account")).content)
    assert stored.appLanguage == "nl"


@pytest.mark.requirement("ACC-008")
async def test_the_app_language_needs_a_sign_in(client: httpx.AsyncClient) -> None:
    response = await client.put(f"/accounts/{uuid4()}/app-language", json={"appLanguage": "nl"})

    assert response.status_code == httpx.codes.UNAUTHORIZED


@pytest.mark.requirement("ACC-006")
async def test_a_reader_cannot_set_the_app_language_of_another_account(
    reader: httpx.AsyncClient, parent: httpx.AsyncClient
) -> None:
    other = await account_id(parent)

    response = await reader.put(f"/accounts/{other}/app-language", json={"appLanguage": "nl"})

    assert (response.status_code, problem(response)) == (403, "not_a_parent")


@pytest.mark.requirement("ACC-006")
async def test_a_parent_who_names_an_unknown_account_for_the_app_language_gets_not_found(
    parent: httpx.AsyncClient,
) -> None:
    response = await parent.put(f"/accounts/{uuid4()}/app-language", json={"appLanguage": "nl"})

    assert (response.status_code, problem(response)) == (404, "account_not_found")


def account(response: httpx.Response) -> models.Account:
    assert response.status_code == httpx.codes.OK
    return models.Account.model_validate_json(response.content)


@pytest.mark.requirement("ACC-009")
async def test_every_answer_with_an_account_holds_its_goals(
    wiring: Wiring, client: httpx.AsyncClient
) -> None:
    _ = await wiring.accounts.create("Bookworm", "reader", "open sesame")
    first = await client.post("/sign-in", json=CREDENTIALS)

    changed = await client.put("/account/goals", json={"goals": ["reading_speed", "vocabulary"]})
    read = await client.get("/account")
    signed_in = await client.post("/sign-in", json=CREDENTIALS)

    assert account(first).goals == []
    for answer in (changed, read, signed_in):
        assert account(answer).goals == ["vocabulary", "reading_speed"]


@pytest.mark.requirement("ACC-009")
@pytest.mark.requirement("API-001")
@pytest.mark.parametrize(
    ("body", "code"),
    [
        ({"goals": []}, "goals_empty"),
        ({"goals": ["spelling"]}, "request_malformed"),
        ({"goals": None}, "request_malformed"),
        ({}, "request_malformed"),
    ],
    ids=["empty", "unknown skill", "null", "missing"],
)
async def test_goals_that_cannot_be_set_are_refused_with_a_code(
    reader: httpx.AsyncClient, body: dict[str, object], code: str
) -> None:
    _ = await reader.put("/account/goals", json={"goals": ["comprehension"]})

    response = await reader.put("/account/goals", json=body)

    assert (response.status_code, problem(response)) == (422, code)
    assert account(await reader.get("/account")).goals == ["comprehension"]


@pytest.mark.requirement("ACC-010")
async def test_goals_and_a_theme_are_those_of_the_signed_in_account_only(
    reader: httpx.AsyncClient, parent: httpx.AsyncClient
) -> None:
    _ = await parent.put("/account/goals", json={"goals": ["vocabulary"]})
    _ = await parent.put("/account/theme", json={"theme": "light"})

    own = account(await reader.get("/account"))

    assert (own.goals, own.theme) == ([], None)


@pytest.mark.requirement("ACC-011")
async def test_the_theme_is_set_returned_and_cleared(reader: httpx.AsyncClient) -> None:
    before = await reader.get("/account")
    response = await reader.put("/account/theme", json={"theme": "dark"})
    after = await reader.get("/account")
    cleared = await reader.put("/account/theme", json={})

    assert (account(response).theme, account(after).theme) == ("dark", "dark")
    assert "theme" not in before.json()
    assert "theme" not in cleared.json()


@pytest.mark.requirement("ACC-011")
@pytest.mark.requirement("API-001")
@pytest.mark.parametrize(
    "body",
    [{"theme": "sepia"}, {"theme": None}, {"theme": 7}, {"colour": "dark"}],
    ids=["unknown theme", "null", "a number", "another name"],
)
async def test_a_theme_that_cannot_be_set_is_refused_with_a_code(
    reader: httpx.AsyncClient, body: dict[str, object]
) -> None:
    _ = await reader.put("/account/theme", json={"theme": "dark"})

    response = await reader.put("/account/theme", json=body)

    assert (response.status_code, problem(response)) == (422, "request_malformed")
    assert account(await reader.get("/account")).theme == "dark"


@pytest.mark.requirement("ACC-008")
async def test_every_answer_with_an_account_holds_its_app_language(
    wiring: Wiring, client: httpx.AsyncClient
) -> None:
    reader_id = await account_id_of(wiring, "Bookworm", "reader")
    await signed_in_as_parent(wiring, client)

    changed = await client.put(f"/accounts/{reader_id}/app-language", json={"appLanguage": "nl"})
    answers = [
        changed,
        await client.put(f"/accounts/{reader_id}/book-languages", json={"bookLanguages": ["en"]}),
        await client.put(f"/accounts/{reader_id}/tier", json=SETTINGS),
    ]
    listed = await client.get("/accounts")
    signed_in = await client.post("/sign-in", json=CREDENTIALS)

    for answer in [*answers, signed_in]:
        assert models.Account.model_validate_json(answer.content).appLanguage == "nl"
    accounts = models.AccountList.model_validate_json(listed.content).accounts
    assert {found.name: found.appLanguage for found in accounts} == {
        "Bookworm": "nl",
        "Parent": None,
    }
