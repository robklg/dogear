"""Unknown words over the HTTP interface."""

import base64
from uuid import UUID

import httpx
import pytest

from dogear_adapters.fakes import ScriptedHardWordFinder, ScriptedPageReader
from dogear_api import models
from dogear_api.composition import Wiring
from dogear_application.ports import ReadPages
from dogear_domain.reading import ReadPage

PHOTO = base64.b64encode(b"\xff\xd8\xff-a-page").decode()
SENTENCE = "The crow was pleased by the flattery of the fox."
PAGE = f"{SENTENCE} It dropped a morsel of cheese."


def sessions(day: int) -> str:
    return f"/reading-sessions/018f4e9b-1a2b-7c3d-9e4f-{day:012}"


def scans(day: int) -> str:
    return f"{sessions(day)}/scans/018f4e9d-3c4d-7e5f-9a6b-{day:012}"


def session(response: httpx.Response) -> models.ReadingSession:
    assert response.status_code == httpx.codes.OK
    return models.ReadingSession.model_validate_json(response.content)


async def added_book(client: httpx.AsyncClient) -> UUID:
    response = await client.post("/books", json={"title": "The Fox and the Crow", "language": "en"})
    assert response.status_code == httpx.codes.CREATED
    return models.Book.model_validate_json(response.content).id


async def stopped(
    client: httpx.AsyncClient, page_reader: ScriptedPageReader, day: int, book: UUID
) -> str:
    """A stopped reading session with the goal vocabulary and a photo of a page."""
    path = sessions(day)
    start = f"2026-03-{day:02}T16:00:00Z"
    stop = f"2026-03-{day:02}T16:20:00Z"
    body = {"bookId": str(book), "startedAt": start, "goals": ["vocabulary"]}
    _ = session(await client.put(path, json=body))
    _ = session(await client.put(f"{path}/stop", json={"stoppedAt": stop}))
    page = ReadPage(number=12, text=PAGE, framing="whole", legibility="clear")
    page_reader.answer = ReadPages(pages=[page], model="a-model")
    photo = {"photo": PHOTO, "mediaType": "image/jpeg", "takenAt": stop}
    assert (await client.put(scans(day), json=photo)).status_code == httpx.codes.OK
    return path


async def assessed(wiring: Wiring, client: httpx.AsyncClient, path: str) -> models.ReadingSession:
    requested = await client.put(f"{path}/assessment-request", json={"language": "en"})
    assert requested.status_code == httpx.codes.NO_CONTENT
    assert await wiring.assessment.assess_next()
    return session(await client.get(path))


def named(*words: str) -> list[dict[str, str]]:
    return [{"text": word, "way": "typed"} for word in words]


@pytest.mark.requirement("WORD-001", "WORD-005")
@pytest.mark.parametrize(
    ("operation", "body"),
    [
        ("summary", {"text": "A fox flatters a crow.", "writtenAt": "2026-03-14T16:25:00Z"}),
        ("completion", {"completedAt": "2026-03-14T16:25:00Z"}),
    ],
)
async def test_the_words_of_a_hand_in_are_asked_about(
    wiring: Wiring,
    reader: httpx.AsyncClient,
    page_reader: ScriptedPageReader,
    operation: str,
    body: dict[str, str],
) -> None:
    book = await added_book(reader)
    path = await stopped(reader, page_reader, 14, book)

    words = {**body, "unknownWords": named("morsel")}
    _ = session(await reader.put(f"{path}/{operation}", json=words))
    found = await assessed(wiring, reader, path)

    assert found.wordQuestions is not None
    (question,) = found.wordQuestions
    assert (question.word, question.askedAgain, question.bookId) == ("morsel", False, book)
    assert question.explanation == "What morsel means."
    assert question.quote == "It dropped a morsel of cheese."
    assert question.page == 12
    assert question.chosenOption is None
    assert found.earned is not None
    assert "unknown_words" in [part.key for part in found.earned.parts]


@pytest.mark.requirement("API-001")
@pytest.mark.parametrize("words", [None, [{"text": "morsel"}], [{"text": "a", "way": "sung"}]])
async def test_words_outside_the_contract_are_refused(
    reader: httpx.AsyncClient,
    page_reader: ScriptedPageReader,
    words: list[dict[str, str]] | None,
) -> None:
    path = await stopped(reader, page_reader, 14, await added_book(reader))
    body = {"completedAt": "2026-03-14T16:25:00Z", "unknownWords": words}

    response = await reader.put(f"{path}/completion", json=body)

    assert response.status_code == httpx.codes.UNPROCESSABLE_ENTITY
    assert models.Problem.model_validate_json(response.content).code == "request_malformed"


@pytest.mark.requirement("WORD-005", "BOOK-017")
async def test_a_question_about_a_word_of_a_deleted_book_keeps_its_quote(
    wiring: Wiring, reader: httpx.AsyncClient, page_reader: ScriptedPageReader
) -> None:
    gone = await added_book(reader)
    first = await stopped(reader, page_reader, 14, gone)
    body = {"completedAt": "2026-03-14T16:25:00Z", "unknownWords": named("morsel")}
    _ = session(await reader.put(f"{first}/completion", json=body))
    _ = await assessed(wiring, reader, first)
    later = await stopped(reader, page_reader, 16, await added_book(reader))
    body = {"completedAt": "2026-03-16T16:25:00Z", "unknownWords": named()}
    _ = session(await reader.put(f"{later}/completion", json=body))
    again = await assessed(wiring, reader, later)
    assert again.wordQuestions is not None
    (question,) = again.wordQuestions
    assert (question.word, question.askedAgain, question.bookId) == ("morsel", True, gone)

    assert (await reader.delete(f"/books/{gone}")).status_code == httpx.codes.NO_CONTENT
    found = session(await reader.get(later))

    assert found.wordQuestions is not None
    (question,) = found.wordQuestions
    assert question.askedAgain
    assert (question.word, question.explanation, question.bookId) == (None, None, None)
    assert question.quote == "It dropped a morsel of cheese."


@pytest.mark.requirement("WORD-006")
async def test_a_reader_is_suggested_words(
    wiring: Wiring, reader: httpx.AsyncClient, page_reader: ScriptedPageReader
) -> None:
    finder = wiring.hard_word_finder
    assert isinstance(finder, ScriptedHardWordFinder)
    finder.answer = ["flattery"]
    path = await stopped(reader, page_reader, 14, await added_book(reader))

    response = await reader.get(f"{path}/word-suggestions")

    assert response.status_code == httpx.codes.OK
    found = models.WordSuggestions.model_validate_json(response.content)
    assert (found.underlined, found.suggested) == ([], ["flattery"])


@pytest.mark.requirement("SES-004")
async def test_an_unknown_reading_session_gets_no_suggestion(reader: httpx.AsyncClient) -> None:
    response = await reader.get(f"{sessions(1)}/word-suggestions")

    assert models.Problem.model_validate_json(response.content).code == "reading_session_unknown"


@pytest.mark.requirement("WORD-008")
async def test_a_reader_reads_their_collection(
    wiring: Wiring, reader: httpx.AsyncClient, page_reader: ScriptedPageReader
) -> None:
    book = await added_book(reader)
    path = await stopped(reader, page_reader, 14, book)
    body = {"completedAt": "2026-03-14T16:25:00Z", "unknownWords": named("morsel")}
    _ = session(await reader.put(f"{path}/completion", json=body))
    _ = await assessed(wiring, reader, path)

    response = await reader.get("/unknown-words")
    beyond = await reader.get("/unknown-words", params={"page": 2})

    found = models.UnknownWordPage.model_validate_json(response.content)
    assert (found.total, found.learned) == (1, 0)
    (word,) = found.words
    assert (word.text, word.language, word.bookId, word.learned) == ("morsel", "en", book, False)
    assert (word.explanation, word.quote, word.page) == (
        "What morsel means.",
        "It dropped a morsel of cheese.",
        12,
    )
    assert models.UnknownWordPage.model_validate_json(beyond.content).words == []


@pytest.mark.requirement("WORD-005", "WORD-013")
async def test_a_typing_mistake_is_told_as_the_word_of_the_book(
    wiring: Wiring, reader: httpx.AsyncClient, page_reader: ScriptedPageReader
) -> None:
    path = await stopped(reader, page_reader, 14, await added_book(reader))
    body = {"completedAt": "2026-03-14T16:25:00Z", "unknownWords": named("morsels")}
    _ = session(await reader.put(f"{path}/completion", json=body))

    found = await assessed(wiring, reader, path)
    collection = await reader.get("/unknown-words")

    assert found.wordQuestions is not None
    (question,) = found.wordQuestions
    assert (question.word, question.explanation) == ("morsel", "What morsel means.")
    (word,) = models.UnknownWordPage.model_validate_json(collection.content).words
    assert (word.text, word.explanation) == ("morsel", "What morsel means.")


@pytest.mark.requirement("WORD-008", "WORD-017")
async def test_a_word_that_no_page_holds_is_explained_without_a_quote(
    wiring: Wiring, reader: httpx.AsyncClient, page_reader: ScriptedPageReader
) -> None:
    path = await stopped(reader, page_reader, 14, await added_book(reader))
    body = {"completedAt": "2026-03-14T16:25:00Z", "unknownWords": named("quondam")}
    _ = session(await reader.put(f"{path}/completion", json=body))

    found = await assessed(wiring, reader, path)
    collection = await reader.get("/unknown-words")

    assert found.wordQuestions is not None
    (question,) = found.wordQuestions
    assert (question.word, question.explanation) == ("quondam", "What quondam usually means.")
    assert (question.quote, question.page) == ("", None)
    (listed,) = models.UnknownWordPage.model_validate_json(collection.content).words
    assert listed.explanation == "What quondam usually means."
    # Left out of the answer, not sent as null.
    assert not {"quote", "page"} & listed.model_fields_set


@pytest.mark.requirement("WORD-008", "API-001")
@pytest.mark.parametrize("page", [0, 2**31])
async def test_a_page_outside_the_contract_is_refused(reader: httpx.AsyncClient, page: int) -> None:
    response = await reader.get("/unknown-words", params={"page": page})

    assert response.status_code == httpx.codes.UNPROCESSABLE_ENTITY
    assert models.Problem.model_validate_json(response.content).code == "request_malformed"
