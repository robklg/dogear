from uuid import UUID

import httpx
import pytest

from dogear_api import models
from dogear_api.composition import Wiring
from dogear_domain.identifiers import BookId

NEW_BOOK = {"title": "The Fox and the Crow", "language": "en"}
MOMENT = "2026-03-14T16:00:00Z"


async def added(client: httpx.AsyncClient) -> UUID:
    response = await client.post("/books", json=NEW_BOOK)
    assert response.status_code == httpx.codes.CREATED
    return models.Book.model_validate_json(response.content).id


async def signed_in(wiring: Wiring, client: httpx.AsyncClient, name: str) -> None:
    _ = await wiring.accounts.create(name, "reader", "open sesame")
    response = await client.post("/sign-in", json={"name": name, "password": "open sesame"})
    assert response.status_code == httpx.codes.OK


@pytest.mark.requirement("BOOK-016")
async def test_a_reader_does_not_see_the_book_of_another(
    wiring: Wiring, reader: httpx.AsyncClient
) -> None:
    added = await reader.post("/books", json=NEW_BOOK)
    await signed_in(wiring, reader, "Owl")

    listed = await reader.get("/books")

    assert added.status_code == httpx.codes.CREATED
    assert listed.json() == {"books": []}


async def signed_in_as_parent_after(wiring: Wiring, client: httpx.AsyncClient) -> None:
    _ = await wiring.accounts.create("Parent", "parent", "open sesame")
    response = await client.post("/sign-in", json={"name": "Parent", "password": "open sesame"})
    assert response.status_code == httpx.codes.OK


@pytest.mark.requirement("BOOK-016")
async def test_a_parent_starts_and_finishes_no_book_of_a_reader(
    wiring: Wiring, reader: httpx.AsyncClient
) -> None:
    book = await added(reader)
    await signed_in_as_parent_after(wiring, reader)
    path = f"/reading-sessions/{UUID(int=201)}"

    started = await reader.put(path, json={"bookId": str(book), "startedAt": MOMENT})
    finished = await reader.put(f"/books/{book}/finished", json={"finishedAt": MOMENT})

    assert (started.status_code, started.json()) == (409, {"code": "book_not_owned"})
    assert (finished.status_code, finished.json()) == (409, {"code": "book_not_owned"})


@pytest.mark.requirement("BOOK-016")
async def test_a_discarded_session_is_told_before_whose_the_book_is(
    wiring: Wiring, reader: httpx.AsyncClient
) -> None:
    book = await added(reader)
    await signed_in_as_parent_after(wiring, reader)
    path = f"/reading-sessions/{UUID(int=201)}"
    discarded = await reader.delete(path)

    started = await reader.put(path, json={"bookId": str(book), "startedAt": MOMENT})

    assert discarded.status_code == httpx.codes.NO_CONTENT
    assert (started.status_code, started.json()) == (409, {"code": "reading_session_discarded"})


@pytest.mark.requirement("BOOK-018")
async def test_a_parent_is_told_whose_a_book_is(wiring: Wiring, reader: httpx.AsyncClient) -> None:
    _ = await added(reader)
    await signed_in_as_parent_after(wiring, reader)
    own = await added(reader)

    listed = models.BookList.model_validate_json((await reader.get("/books")).content)

    assert [each.belongsTo for each in listed.books] == [["Bookworm"], None]
    assert listed.books[1].id == own
    assert (await reader.get("/books")).text.count("belongsTo") == 1


@pytest.mark.requirement("BOOK-018")
async def test_a_book_that_nobody_has_has_an_empty_list_of_accounts(
    wiring: Wiring, reader: httpx.AsyncClient
) -> None:
    book = await added(reader)
    async with wiring.database.begin() as work:
        for owner in (await work.books.owners())[BookId(book)]:
            await work.books.unlink(BookId(book), owner)
    await signed_in_as_parent_after(wiring, reader)

    listed = await reader.get("/books")

    assert listed.json()["books"][0]["belongsTo"] == []


@pytest.mark.requirement("BOOK-017")
async def test_a_deleted_book_is_gone(reader: httpx.AsyncClient) -> None:
    book = await added(reader)

    deleted = await reader.delete(f"/books/{book}")
    repeated = await reader.delete(f"/books/{book}")

    assert (deleted.status_code, deleted.content) == (httpx.codes.NO_CONTENT, b"")
    assert (repeated.status_code, repeated.json()) == (404, {"code": "book_unknown"})
    assert (await reader.get("/books")).json() == {"books": []}


@pytest.mark.requirement("BOOK-017")
async def test_a_book_with_much_read_in_it_stays(reader: httpx.AsyncClient) -> None:
    book = await added(reader)
    path = f"/reading-sessions/{UUID(int=201)}"
    _ = await reader.put(path, json={"bookId": str(book), "startedAt": "2026-03-14T16:00:00Z"})
    _ = await reader.put(f"{path}/stop", json={"stoppedAt": "2026-03-14T16:31:00Z"})
    summary = {"text": "A fox.", "writtenAt": "2026-03-14T16:35:00Z"}
    handed_in = await reader.put(f"{path}/summary", json=summary)

    refused = await reader.delete(f"/books/{book}")

    assert handed_in.status_code == httpx.codes.OK
    assert (refused.status_code, refused.json()) == (409, {"code": "book_read_too_much"})
