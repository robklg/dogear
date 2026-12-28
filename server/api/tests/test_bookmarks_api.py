from datetime import date
from uuid import UUID

import httpx
import pytest

from dogear_adapters.fakes import MemoryDatabase, ScriptedReteller
from dogear_api import models
from dogear_api.composition import Wiring
from dogear_domain.accounts import BirthDate
from dogear_domain.identifiers import ReadingSessionId
from dogear_domain.reading import EventNote, StoryNote, StoryNoteSet
from dogear_domain.rejection import Rejected

SESSION_ID = UUID("018f4e9b-1a2b-7c3d-9e4f-5a6b7c8d9e0f")
SESSION = f"/reading-sessions/{SESSION_ID}"
RETELLING = f"{SESSION}/retellings/nl"
START = "2026-03-14T16:00:00Z"
STOP = "2026-03-14T16:20:00Z"


def problem(response: httpx.Response) -> str:
    return models.Problem.model_validate_json(response.content).code


async def handed_in(client: httpx.AsyncClient, *, hand_in: bool = True) -> UUID:
    added = await client.post("/books", json={"title": "The Fox and the Crow", "language": "en"})
    book = models.Book.model_validate_json(added.content).id
    _ = await client.put(SESSION, json={"bookId": str(book), "startedAt": START})
    _ = await client.put(f"{SESSION}/stop", json={"stoppedAt": STOP})
    if hand_in:
        _ = await client.put(f"{SESSION}/completion", json={"completedAt": STOP})
    return book


def noted(wiring: Wiring) -> None:
    database = wiring.database
    assert isinstance(database, MemoryDatabase)
    session = ReadingSessionId(SESSION_ID)
    note = StoryNote(EventNote("The fox waits.", "", "waits"), quoted=True, page=None)
    database.state.story_notes[session] = StoryNoteSet(session, "a-writer", "story-notes-1", [note])
    # No question is to come, so nothing holds the retelling back.
    database.state.pending.clear()


@pytest.mark.requirement("SES-009")
async def test_the_bookmarks_of_a_reader_are_listed(reader: httpx.AsyncClient) -> None:
    book = await handed_in(reader)

    listed = await reader.get("/bookmarks")

    assert listed.status_code == httpx.codes.OK
    (bookmark,) = models.BookmarkList.model_validate_json(listed.content).bookmarks
    assert (bookmark.bookId, bookmark.readingSessionId, bookmark.hasStory) == (
        book,
        SESSION_ID,
        False,
    )
    assert "lastPage" not in listed.text
    assert "wordsRead" not in listed.text


@pytest.mark.requirement("RETELL-001")
async def test_a_retelling_is_answered_once_there_is_one(
    wiring: Wiring, reader: httpx.AsyncClient
) -> None:
    _ = await handed_in(reader)

    awaited = await reader.put(RETELLING)
    noted(wiring)
    told = await reader.put(RETELLING)

    assert (awaited.status_code, awaited.json()) == (httpx.codes.OK, {"language": "nl"})
    assert (told.status_code, told.json()) == (
        httpx.codes.OK,
        {"language": "nl", "text": "A retelling in nl."},
    )


@pytest.mark.requirement("RETELL-005")
async def test_a_retelling_is_asked_for_the_ages_of_the_account_that_is_signed_in(
    wiring: Wiring, reteller: ScriptedReteller, reader: httpx.AsyncClient
) -> None:
    database = wiring.database
    assert isinstance(database, MemoryDatabase)
    (account,) = [each.account for each in database.state.credentials.values()]
    async with database.begin() as work:
        await work.accounts.set_tier(account.id, BirthDate(date(2017, 1, 1)), None)
    _ = await handed_in(reader)
    noted(wiring)

    _ = await reader.put(RETELLING)

    assert reteller.ages == [(9, 11)]


@pytest.mark.requirement("RETELL-001")
async def test_an_outage_of_the_reteller_is_told_as_a_code(
    wiring: Wiring, reteller: ScriptedReteller, reader: httpx.AsyncClient
) -> None:
    _ = await handed_in(reader)
    noted(wiring)
    reteller.answers = [Rejected("retelling_unavailable")]

    response = await reader.put(RETELLING)

    assert (response.status_code, problem(response)) == (
        httpx.codes.SERVICE_UNAVAILABLE,
        "retelling_unavailable",
    )


@pytest.mark.requirement("API-001")
@pytest.mark.parametrize(
    ("path", "status", "code"),
    [
        (RETELLING, httpx.codes.CONFLICT, "reading_session_not_completed"),
        (f"{SESSION}/retellings/xx", httpx.codes.UNPROCESSABLE_ENTITY, "language_malformed"),
        (
            "/reading-sessions/018f4e9b-1a2b-7c3d-9e4f-000000000000/retellings/nl",
            httpx.codes.NOT_FOUND,
            "reading_session_unknown",
        ),
    ],
)
async def test_a_refused_retelling_names_the_reason_as_a_code(
    reader: httpx.AsyncClient, path: str, status: int, code: str
) -> None:
    _ = await handed_in(reader, hand_in=False)

    response = await reader.put(path)

    assert (response.status_code, problem(response)) == (status, code)
