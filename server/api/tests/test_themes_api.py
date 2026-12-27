"""The themes over the HTTP interface: the list, a purchase and the choice."""

from datetime import date, timedelta
from uuid import UUID

import httpx
import pytest

from dogear_api import models
from dogear_api.composition import Wiring

# Eleven days in a row of 30 minutes: 710 points, above the price of the first theme.
DAYS = tuple(date(2026, 3, 1) + timedelta(days=number) for number in range(11))


def themes_of(response: httpx.Response) -> models.ThemeList:
    assert response.status_code == httpx.codes.OK
    return models.ThemeList.model_validate_json(response.content)


def account_of(response: httpx.Response) -> models.Account:
    assert response.status_code == httpx.codes.OK
    return models.Account.model_validate_json(response.content)


def refusal(response: httpx.Response) -> tuple[int, str]:
    return response.status_code, models.Problem.model_validate_json(response.content).code


async def read(client: httpx.AsyncClient, on: date) -> None:
    """A handed-in reading session of 30 minutes in a book of its own."""
    book = await client.post("/books", json={"title": "The Fox and the Crow", "language": "en"})
    identifier = models.Book.model_validate_json(book.content).id
    session = UUID(f"018f4e9b-1a2b-7c3d-9e4f-{on.toordinal():012}")
    path = f"/reading-sessions/{session}"
    stop = f"{on.isoformat()}T16:30:00Z"
    body = {"bookId": str(identifier), "startedAt": f"{on.isoformat()}T16:00:00Z"}
    for url, content in (
        (path, body),
        (f"{path}/stop", {"stoppedAt": stop}),
        (f"{path}/completion", {"completedAt": stop}),
        (f"{path}/assessment-request", {"language": "en"}),
    ):
        assert (await client.put(url, json=content)).is_success


async def earn(client: httpx.AsyncClient) -> None:
    for day in DAYS:
        await read(client, day)


async def balance(client: httpx.AsyncClient) -> int:
    return models.Balance.model_validate_json((await client.get("/balance")).content).points


async def buy(client: httpx.AsyncClient, theme: str, price: int) -> httpx.Response:
    return await client.post("/account/themes", json={"theme": theme, "price": price})


@pytest.mark.requirement("THEME-005")
async def test_the_list_holds_each_further_theme_and_the_balance(
    reader: httpx.AsyncClient,
) -> None:
    response = await reader.get("/account/themes")

    assert response.json() == {
        "points": 0,
        "themes": [
            {"theme": "meadow", "owned": False, "price": 700},
            {"theme": "deep_sea", "owned": False, "price": 1400},
            {"theme": "strawberry", "owned": False, "price": 2100},
            {
                "theme": "campfire",
                "owned": False,
                "condition": {"kind": "streak_days", "target": 30, "reached": 0},
            },
            {
                "theme": "treasure_map",
                "owned": False,
                "condition": {"kind": "finished_books", "target": 5, "reached": 0},
            },
            {
                "theme": "northern_lights",
                "owned": False,
                "condition": {"kind": "met_challenges", "target": 5, "reached": 0},
            },
        ],
    }


@pytest.mark.requirement("THEME-001", "THEME-007", "SCORE-005")
async def test_a_bought_theme_is_paid_and_can_be_chosen(reader: httpx.AsyncClient) -> None:
    await earn(reader)
    before = await balance(reader)

    bought = themes_of(await buy(reader, "meadow", 700))
    unchanged = account_of(await reader.get("/account"))
    chosen = account_of(await reader.put("/account/theme", json={"theme": "meadow"}))

    assert (before, bought.points, await balance(reader)) == (710, 10, 10)
    assert [each.theme for each in bought.themes if each.owned] == ["meadow"]
    assert bought == themes_of(await reader.get("/account/themes"))
    assert unchanged.theme is None
    assert chosen.theme == "meadow"


@pytest.mark.requirement("THEME-007", "API-001")
async def test_a_theme_that_is_not_owned_is_not_chosen(reader: httpx.AsyncClient) -> None:
    _ = await reader.put("/account/theme", json={"theme": "dark"})

    response = await reader.put("/account/theme", json={"theme": "meadow"})

    assert refusal(response) == (409, "theme_not_owned")
    assert account_of(await reader.get("/account")).theme == "dark"


@pytest.mark.requirement("THEME-006", "API-001")
@pytest.mark.parametrize(
    ("theme", "price", "code"),
    [
        ("dark", 700, "theme_owned"),
        ("meadow", 600, "theme_not_for_sale"),
        ("campfire", 700, "theme_not_for_sale"),
        ("deep_sea", 1400, "balance_too_low"),
    ],
)
async def test_a_refused_purchase_has_its_code(
    reader: httpx.AsyncClient, theme: str, price: int, code: str
) -> None:
    await earn(reader)

    response = await buy(reader, theme, price)

    assert refusal(response) == (409, code)
    assert await balance(reader) == 710


@pytest.mark.requirement("THEME-006", "API-001")
@pytest.mark.parametrize(
    "body",
    [
        {"theme": "sepia", "price": 700},
        {"theme": "meadow", "price": 0},
        {"theme": "meadow"},
        {"price": 700},
    ],
    ids=["unknown theme", "a price of zero", "no price", "no theme"],
)
async def test_a_purchase_outside_the_contract_is_refused(
    reader: httpx.AsyncClient, body: dict[str, object]
) -> None:
    response = await reader.post("/account/themes", json=body)

    assert refusal(response) == (422, "request_malformed")


@pytest.mark.requirement("THEME-005")
async def test_a_purchase_of_a_reader_shows_in_no_answer_to_a_parent(
    wiring: Wiring, reader: httpx.AsyncClient
) -> None:
    await earn(reader)
    _ = themes_of(await buy(reader, "meadow", 700))
    _ = await wiring.accounts.create("Parent", "parent", "open sesame")
    _ = await reader.post("/sign-in", json={"name": "Parent", "password": "open sesame"})
    parent = reader

    own = themes_of(await parent.get("/account/themes"))
    household = await parent.get("/accounts")

    assert (own.points, [each.theme for each in own.themes if each.owned]) == (0, [])
    assert "meadow" not in household.text
