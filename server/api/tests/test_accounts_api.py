import httpx
import pytest

from dogear_api import models
from dogear_api.composition import Wiring, build_app

CREDENTIALS = {"name": "Bookworm", "password": "open sesame"}


def problem(response: httpx.Response) -> str:
    return models.Problem.model_validate_json(response.content).code


async def test_the_core_server_reports_its_health(client: httpx.AsyncClient) -> None:
    response = await client.get("/health")

    assert response.status_code == httpx.codes.OK
    assert models.Health.model_validate_json(response.content).status == "ok"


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
@pytest.mark.parametrize("path", ["/account", "/books"])
async def test_a_request_without_a_sign_in_is_refused_with_a_code(
    client: httpx.AsyncClient, path: str
) -> None:
    response = await client.get(path)

    assert response.status_code == httpx.codes.UNAUTHORIZED
    assert problem(response) == "not_signed_in"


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
