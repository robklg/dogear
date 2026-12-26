from uuid import UUID

import httpx
import pytest

from dogear_api import models

START = "2026-03-14T16:00:00Z"
STOP = "2026-03-14T16:20:00Z"
FINISH = "2026-03-14T16:30:00Z"


@pytest.mark.requirement("API-003", "SES-012")
async def test_a_finished_book_comes_with_its_statistics(reader: httpx.AsyncClient) -> None:
    added = await reader.post("/books", json={"title": "The Fox and the Crow", "language": "en"})
    book = models.Book.model_validate_json(added.content).id
    path = f"/reading-sessions/{UUID(int=201)}"
    _ = await reader.put(path, json={"bookId": str(book), "startedAt": START})
    _ = await reader.put(f"{path}/stop", json={"stoppedAt": STOP})
    _ = await reader.put(f"{path}/completion", json={"completedAt": STOP})
    # Until the device tells that the pages are complete, the score counts no time.
    _ = await reader.put(f"{path}/assessment-request", json={"language": "en"})
    _ = await reader.put(f"/books/{book}/finished", json={"finishedAt": FINISH})

    response = await reader.get("/finished-books")

    assert response.status_code == httpx.codes.OK
    assert response.json() == {
        "finishedBooks": [
            {
                "bookId": str(book),
                "finishedAt": FINISH,
                "statistics": [
                    {"key": "reading_sessions", "value": 1},
                    {"key": "reading_minutes", "value": 20},
                    {"key": "pages", "value": 0},
                    {"key": "points", "value": 10},
                ],
            }
        ]
    }


@pytest.mark.requirement("SES-012")
async def test_an_account_without_a_finish_has_no_finished_book(reader: httpx.AsyncClient) -> None:
    response = await reader.get("/finished-books")

    assert (response.status_code, response.json()) == (200, {"finishedBooks": []})
