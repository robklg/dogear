from uuid import UUID

import httpx
import pytest

from dogear_api import models

START = "2026-03-14T16:00:00Z"
STOP = "2026-03-14T16:20:00Z"


async def handed_in(client: httpx.AsyncClient) -> UUID:
    added = await client.post("/books", json={"title": "The Fox and the Crow", "language": "en"})
    book = models.Book.model_validate_json(added.content).id
    path = f"/reading-sessions/{UUID(int=201)}"
    _ = await client.put(path, json={"bookId": str(book), "startedAt": START})
    _ = await client.put(f"{path}/stop", json={"stoppedAt": STOP})
    _ = await client.put(f"{path}/completion", json={"completedAt": STOP})
    # Until the device tells that the pages are complete, the score counts no time.
    _ = await client.put(f"{path}/assessment-request", json={"language": "en"})
    return book


@pytest.mark.requirement("API-003", "SES-011")
async def test_each_statistic_is_a_key_and_a_whole_number(reader: httpx.AsyncClient) -> None:
    book = await handed_in(reader)

    response = await reader.get(f"/books/{book}/progress")

    assert response.status_code == httpx.codes.OK
    assert response.json() == {
        "statistics": [
            {"key": "reading_sessions", "value": 1},
            {"key": "reading_minutes", "value": 20},
            {"key": "pages", "value": 0},
            {"key": "points", "value": 40},
            {"key": "days_read", "value": 1},
        ]
    }


@pytest.mark.requirement("BOOK-016")
async def test_a_book_that_is_not_seen_has_no_book_progress(reader: httpx.AsyncClient) -> None:
    response = await reader.get(f"/books/{UUID(int=999)}/progress")

    assert (response.status_code, response.json()) == (404, {"code": "book_unknown"})


@pytest.mark.requirement("BOOK-016")
async def test_book_progress_needs_a_sign_in(client: httpx.AsyncClient) -> None:
    response = await client.get(f"/books/{UUID(int=999)}/progress")

    assert (response.status_code, response.json()) == (401, {"code": "not_signed_in"})
