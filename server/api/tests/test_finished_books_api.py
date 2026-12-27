import base64
from uuid import UUID

import httpx
import pytest

from dogear_adapters.fakes import ScriptedPageReader
from dogear_api import models
from dogear_api.composition import Wiring
from dogear_application.ports import ReadPages
from dogear_domain.reading import ReadPage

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
                    {"key": "points", "value": 40},
                    {"key": "days_read", "value": 1},
                ],
            }
        ]
    }


async def read_with_a_word(
    wiring: Wiring,
    client: httpx.AsyncClient,
    page_reader: ScriptedPageReader,
    day: int,
    words: list[dict[str, str]],
) -> tuple[UUID, models.ReadingSession]:
    """An assessed reading session of 20 minutes of a book of its own, with a page."""
    added = await client.post("/books", json={"title": "The Fox and the Crow", "language": "en"})
    book = models.Book.model_validate_json(added.content).id
    path = f"/reading-sessions/{UUID(int=200 + day)}"
    start, stop = f"2026-03-{day}T16:00:00Z", f"2026-03-{day}T16:20:00Z"
    body = {"bookId": str(book), "startedAt": start, "goals": ["vocabulary"]}
    _ = await client.put(path, json=body)
    _ = await client.put(f"{path}/stop", json={"stoppedAt": stop})
    text = "The crow dropped a morsel of cheese."
    page = ReadPage(number=12, text=text, framing="whole", legibility="clear")
    page_reader.answer = ReadPages(pages=[page], model="a-model")
    photo = {
        "photo": base64.b64encode(b"\xff\xd8\xff-a-page").decode(),
        "mediaType": "image/jpeg",
        "takenAt": stop,
    }
    _ = await client.put(f"{path}/scans/{UUID(int=300 + day)}", json=photo)
    _ = await client.put(f"{path}/completion", json={"completedAt": stop, "unknownWords": words})
    _ = await client.put(f"{path}/assessment-request", json={"language": "en"})
    assert await wiring.assessment.assess_next()
    found = await client.get(path)
    return book, models.ReadingSession.model_validate_json(found.content)


@pytest.mark.requirement("SES-016")
async def test_both_answers_hold_the_days_the_average_of_pages_and_the_words_learned(
    wiring: Wiring, reader: httpx.AsyncClient, page_reader: ScriptedPageReader
) -> None:
    book, _ = await read_with_a_word(
        wiring, reader, page_reader, 14, [{"text": "morsel", "way": "typed"}]
    )
    # The word is asked again in a later reading session, and answered right.
    _, later = await read_with_a_word(wiring, reader, page_reader, 16, [])
    assert later.wordQuestions is not None
    (question,) = later.wordQuestions
    answer = {"option": question.rightOption}
    path = f"/reading-sessions/{UUID(int=216)}/answers/{question.id}"
    assert (await reader.put(path, json=answer)).status_code == httpx.codes.OK

    progress = await reader.get(f"/books/{book}/progress")
    finished_at = {"finishedAt": "2026-03-17T16:00:00Z"}
    _ = await reader.put(f"/books/{book}/finished", json=finished_at)
    finished = await reader.get("/finished-books")

    before = models.StatisticList.model_validate_json(progress.content).statistics
    (listed,) = models.FinishedBookList.model_validate_json(finished.content).finishedBooks
    for statistics in (before, listed.statistics):
        values = {each.key: each.value for each in statistics}
        new = (values["days_read"], values["average_pages"], values["words_learned"])
        assert new == (1, 1, 1)


@pytest.mark.requirement("SES-012")
async def test_an_account_without_a_finish_has_no_finished_book(reader: httpx.AsyncClient) -> None:
    response = await reader.get("/finished-books")

    assert (response.status_code, response.json()) == (200, {"finishedBooks": []})
