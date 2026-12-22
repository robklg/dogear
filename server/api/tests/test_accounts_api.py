from collections.abc import AsyncGenerator
from uuid import uuid4

import httpx
import pytest

from dogear_api import models
from dogear_api.composition import Wiring, build_app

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
