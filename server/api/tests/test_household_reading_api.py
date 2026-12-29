from uuid import UUID

import httpx
import pytest

from dogear_api import models
from dogear_api.composition import Wiring
from dogear_domain.accounts import Account, Role

START = "2026-03-14T16:00:00Z"
STOP = "2026-03-14T16:20:00Z"
OPERATIONS = ("reading", "statistics")
TITLE = "The Fox and the Crow"


async def account(wiring: Wiring, name: str, role: Role) -> Account:
    found = await wiring.accounts.create(name, role, "open sesame")
    assert isinstance(found, Account)
    return found


async def sign_in(client: httpx.AsyncClient, name: str) -> None:
    response = await client.post("/sign-in", json={"name": name, "password": "open sesame"})
    assert response.status_code == httpx.codes.OK


@pytest.fixture
async def child(wiring: Wiring) -> Account:
    return await account(wiring, "Bookworm", "reader")


@pytest.fixture
async def parent(wiring: Wiring) -> Account:
    return await account(wiring, "Parent", "parent")


async def read_a_book(client: httpx.AsyncClient, book: dict[str, str | int]) -> str:
    """The signed-in account adds a book and reads in it for 20 minutes."""
    added = await client.post("/books", json=book)
    assert added.status_code == httpx.codes.CREATED
    book_id = str(models.Book.model_validate_json(added.content).id)
    path = f"/reading-sessions/{UUID(int=201)}"
    _ = await client.put(path, json={"bookId": book_id, "startedAt": START})
    _ = await client.put(f"{path}/stop", json={"stoppedAt": STOP})
    _ = await client.put(f"{path}/completion", json={"completedAt": STOP})
    # Until the device tells that the pages are complete, the score counts no time.
    _ = await client.put(f"{path}/assessment-request", json={"language": "en"})
    return book_id


@pytest.mark.requirement("ACC-012", "API-001")
@pytest.mark.parametrize("operation", OPERATIONS)
async def test_a_reader_is_refused_as_no_parent(
    client: httpx.AsyncClient, child: Account, parent: Account, operation: str
) -> None:
    await sign_in(client, "Bookworm")

    for about in (parent.id, UUID(int=999), child.id):
        response = await client.get(f"/accounts/{about}/{operation}")

        assert (response.status_code, response.json()) == (403, {"code": "not_a_parent"})


@pytest.mark.requirement("ACC-012", "API-001")
@pytest.mark.parametrize("operation", OPERATIONS)
async def test_a_parent_is_refused_an_account_that_is_no_readers(
    client: httpx.AsyncClient, wiring: Wiring, parent: Account, operation: str
) -> None:
    other = await account(wiring, "Other parent", "parent")
    await sign_in(client, "Parent")

    unknown = await client.get(f"/accounts/{UUID(int=999)}/{operation}")

    assert (unknown.status_code, unknown.json()) == (404, {"code": "account_not_found"})
    for about in (other.id, parent.id):
        response = await client.get(f"/accounts/{about}/{operation}")

        assert (response.status_code, response.json()) == (422, {"code": "account_not_a_reader"})


@pytest.mark.requirement("STAT-013", "API-001")
@pytest.mark.usefixtures("parent")
async def test_a_reader_without_a_reading_session_has_no_streak_and_no_book(
    client: httpx.AsyncClient, child: Account
) -> None:
    await sign_in(client, "Parent")

    response = await client.get(f"/accounts/{child.id}/reading")

    assert (response.status_code, response.json()) == (200, {"days": []})


@pytest.mark.requirement("STAT-013", "ACC-012")
@pytest.mark.usefixtures("parent")
async def test_the_overview_holds_the_days_the_streak_and_the_book(
    client: httpx.AsyncClient, child: Account
) -> None:
    await sign_in(client, "Bookworm")
    book_id = await read_a_book(
        client, {"title": TITLE, "language": "en", "author": "Aesop", "pageCount": 48}
    )
    await sign_in(client, "Parent")

    response = await client.get(f"/accounts/{child.id}/reading")

    assert response.json() == {
        "days": [{"day": "2026-03-14", "minutes": 20}],
        "streak": {"days": 1, "lastDay": "2026-03-14"},
        "bookReadLast": {
            "book": {
                "id": book_id,
                "title": TITLE,
                "language": "en",
                "author": "Aesop",
                "pageCount": 48,
                "hasCover": False,
            },
            "finished": False,
        },
    }


@pytest.mark.requirement("STAT-014", "ACC-012")
@pytest.mark.usefixtures("parent")
async def test_the_statistics_of_a_reader_name_their_books(
    client: httpx.AsyncClient, child: Account
) -> None:
    await sign_in(client, "Bookworm")
    book_id = await read_a_book(client, {"title": TITLE, "language": "en"})
    own = await client.get("/statistics")
    await sign_in(client, "Parent")

    response = await client.get(f"/accounts/{child.id}/statistics")

    assert "bookTitles" not in own.json()
    assert response.status_code == httpx.codes.OK
    assert response.json() == {
        "readingSessions": own.json()["readingSessions"],
        "bookTitles": [{"bookId": book_id, "title": TITLE}],
    }


@pytest.mark.requirement("STAT-014")
@pytest.mark.usefixtures("parent")
async def test_a_reader_without_a_reading_session_has_empty_lists(
    client: httpx.AsyncClient, child: Account
) -> None:
    await sign_in(client, "Parent")

    response = await client.get(f"/accounts/{child.id}/statistics")

    assert response.json() == {"readingSessions": [], "bookTitles": []}
