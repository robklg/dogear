from uuid import UUID

import httpx
import pytest

from dogear_api import models

START = "2026-03-14T16:00:00Z"
STOP = "2026-03-14T16:20:00Z"


@pytest.mark.requirement("API-003", "STAT-004")
async def test_the_statistics_over_time_hold_each_handed_in_reading_session(
    reader: httpx.AsyncClient,
) -> None:
    added = await reader.post("/books", json={"title": "The Fox and the Crow", "language": "en"})
    book = models.Book.model_validate_json(added.content).id
    path = f"/reading-sessions/{UUID(int=201)}"
    _ = await reader.put(path, json={"bookId": str(book), "startedAt": START})
    _ = await reader.put(f"{path}/stop", json={"stoppedAt": STOP})
    _ = await reader.put(f"{path}/completion", json={"completedAt": STOP})
    # Until the device tells that the pages are complete, the score counts no time.
    _ = await reader.put(f"{path}/assessment-request", json={"language": "en"})

    response = await reader.get("/statistics")

    assert response.status_code == httpx.codes.OK
    assert response.json() == {
        "readingSessions": [
            {
                "bookId": str(book),
                "day": "2026-03-14",
                "language": "en",
                "startsBook": True,
                "statistics": [{"key": "reading_minutes", "value": 20}],
            }
        ]
    }


@pytest.mark.requirement("STAT-004")
async def test_an_account_without_a_reading_session_has_nothing_over_time(
    reader: httpx.AsyncClient,
) -> None:
    response = await reader.get("/statistics")

    assert (response.status_code, response.json()) == (200, {"readingSessions": []})
