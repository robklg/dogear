import base64
from datetime import date
from uuid import UUID

import httpx
import pytest

from dogear_adapters.fakes import ScriptedPageReader
from dogear_api import models
from dogear_api.composition import Wiring
from dogear_application.ports import ReadPages
from dogear_domain.accounts import Account, Role
from dogear_domain.reading import ReadPage

START = "2026-03-14T16:00:00Z"
STOP = "2026-03-14T16:20:00Z"
OPERATIONS = (
    "reading",
    "statistics",
    "reading-sessions",
    "books",
    f"reading-sessions/{UUID(int=201)}",
)
TITLE = "The Fox and the Crow"
PHOTO = base64.b64encode(b"\xff\xd8\xff-a-page").decode()
PAGE = "The crow was pleased by the flattery of the fox. It dropped a morsel of cheese."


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


@pytest.mark.requirement("STAT-015", "ACC-012")
@pytest.mark.usefixtures("parent")
async def test_the_reading_sessions_of_a_reader_are_listed_with_their_book(
    client: httpx.AsyncClient, child: Account
) -> None:
    await sign_in(client, "Bookworm")
    book_id = await read_a_book(client, {"title": TITLE, "language": "en"})
    await sign_in(client, "Parent")

    response = await client.get(f"/accounts/{child.id}/reading-sessions")

    assert response.status_code == httpx.codes.OK
    assert response.json() == {
        "readingSessions": [
            {
                "id": str(UUID(int=201)),
                "book": {"id": book_id, "title": TITLE, "language": "en", "hasCover": False},
                "day": "2026-03-14",
                "startedAt": START,
                "handedIn": True,
                "statistics": [
                    {"key": "reading_minutes", "value": 20},
                    {"key": "points", "value": 40},
                ],
            }
        ],
        "more": False,
    }


@pytest.mark.requirement("STAT-015")
@pytest.mark.usefixtures("parent")
async def test_the_list_is_narrowed_to_a_book_and_a_page(
    client: httpx.AsyncClient, child: Account
) -> None:
    await sign_in(client, "Bookworm")
    book_id = await read_a_book(client, {"title": TITLE, "language": "en"})
    await sign_in(client, "Parent")
    path = f"/accounts/{child.id}/reading-sessions"

    of_book = await client.get(path, params={"book": book_id})
    of_another = await client.get(path, params={"book": str(UUID(int=999))})
    past_the_end = await client.get(path, params={"page": 2})

    assert (
        len(models.ReadingSessionsOfReader.model_validate_json(of_book.content).readingSessions)
        == 1
    )
    assert of_another.json() == {"readingSessions": [], "more": False}
    assert past_the_end.json() == {"readingSessions": [], "more": False}


@pytest.mark.requirement("STAT-015", "API-001")
@pytest.mark.usefixtures("parent")
@pytest.mark.parametrize(
    "query",
    [{"page": "0"}, {"page": str(2**31)}, {"book": "a-fox"}],
    ids=["page zero", "page above int32", "no identifier"],
)
async def test_a_malformed_request_for_reading_sessions_is_refused(
    client: httpx.AsyncClient, child: Account, query: dict[str, str]
) -> None:
    await sign_in(client, "Parent")

    response = await client.get(f"/accounts/{child.id}/reading-sessions", params=query)

    assert (response.status_code, response.json()) == (422, {"code": "request_malformed"})


@pytest.mark.requirement("STAT-018", "ACC-012")
@pytest.mark.usefixtures("parent")
async def test_the_books_of_a_reader_leave_out_a_field_without_a_value(
    client: httpx.AsyncClient, child: Account
) -> None:
    await sign_in(client, "Bookworm")
    book_id = await read_a_book(client, {"title": TITLE, "language": "en"})
    await sign_in(client, "Parent")

    response = await client.get(f"/accounts/{child.id}/books")

    assert response.status_code == httpx.codes.OK
    assert response.json() == {
        "books": [
            {
                "book": {"id": book_id, "title": TITLE, "language": "en", "hasCover": False},
                "statistics": [
                    {"key": "reading_sessions", "value": 1},
                    {"key": "reading_minutes", "value": 20},
                    {"key": "pages", "value": 0},
                    {"key": "points", "value": 40},
                    {"key": "days_read", "value": 1},
                ],
                "figures": [],
                "usualFigures": [],
            }
        ]
    }


async def read_with_words(
    wiring: Wiring, client: httpx.AsyncClient, page_reader: ScriptedPageReader
) -> str:
    """The signed-in reader reads a page with a word to ask about, and answers each question."""
    added = await client.post("/books", json={"title": TITLE, "language": "en"})
    book = str(models.Book.model_validate_json(added.content).id)
    path = f"/reading-sessions/{UUID(int=201)}"
    goals = ["comprehension", "vocabulary"]
    _ = await client.put(path, json={"bookId": book, "startedAt": START, "goals": goals})
    _ = await client.put(f"{path}/stop", json={"stoppedAt": STOP})
    page = ReadPage(number=12, text=PAGE, framing="whole", legibility="clear")
    page_reader.answer = ReadPages(pages=[page], model="a-model")
    photo = {"photo": PHOTO, "mediaType": "image/jpeg", "takenAt": STOP}
    _ = await client.put(f"{path}/scans/{UUID(int=301)}", json=photo)
    body = {
        "text": "A fox flatters a crow.",
        "writtenAt": STOP,
        "unknownWords": [{"text": "morsel", "way": "typed"}],
    }
    _ = await client.put(f"{path}/summary", json=body)
    _ = await client.put(f"{path}/assessment-request", json={"language": "en"})
    assert await wiring.assessment.assess_next()
    found = models.ReadingSession.model_validate_json((await client.get(path)).content)
    questions = [
        *(found.questions or ()),
        *(found.inferentialQuestions or ()),
        *(found.wordQuestions or ()),
    ]
    for question in questions:
        answer = {"option": question.rightOption}
        assert (await client.put(f"{path}/answers/{question.id}", json=answer)).is_success
    return book


@pytest.mark.requirement("SES-021", "API-001")
@pytest.mark.usefixtures("parent")
async def test_a_reading_session_of_a_reader_holds_what_the_reader_gets_and_more(
    wiring: Wiring, client: httpx.AsyncClient, child: Account, page_reader: ScriptedPageReader
) -> None:
    await sign_in(client, "Bookworm")
    book_id = await read_with_words(wiring, client, page_reader)
    own = await client.get(f"/reading-sessions/{UUID(int=201)}")
    books = models.BookList.model_validate_json((await client.get("/books")).content)
    await sign_in(client, "Parent")

    response = await client.get(f"/accounts/{child.id}/reading-sessions/{UUID(int=201)}")

    assert response.status_code == httpx.codes.OK
    found = models.ReadingSession.model_validate_json(response.content)
    more = {"book", "day", "unknownWords"}
    assert found.model_dump(mode="json", exclude_unset=True, exclude=more) == own.json()
    assert found.summaryFindings
    assert found.inferentialQuestions
    assert (found.book, found.day) == (books.books[0], date(2026, 3, 14))
    assert found.unknownWords is not None
    (word,) = found.unknownWords
    assert word.model_dump(mode="json", exclude_unset=True, exclude={"id"}) == {
        "text": "morsel",
        "language": "en",
        "bookId": book_id,
        "learned": False,
        "explanation": "What morsel means.",
        "quote": "It dropped a morsel of cheese.",
        "page": 12,
    }


@pytest.mark.requirement("SES-021", "API-001")
@pytest.mark.usefixtures("parent")
async def test_a_reading_session_without_a_search_holds_no_unknown_words(
    client: httpx.AsyncClient, child: Account
) -> None:
    await sign_in(client, "Bookworm")
    _ = await read_a_book(client, {"title": TITLE, "language": "en"})
    await sign_in(client, "Parent")

    response = await client.get(f"/accounts/{child.id}/reading-sessions/{UUID(int=201)}")

    assert response.status_code == httpx.codes.OK
    found = models.ReadingSession.model_validate_json(response.content)
    assert not {"unknownWords", "summary"} & found.model_fields_set


@pytest.mark.requirement("SES-021", "API-001")
@pytest.mark.usefixtures("parent")
async def test_a_reading_session_that_the_reader_has_not_is_unknown(
    client: httpx.AsyncClient, child: Account
) -> None:
    await sign_in(client, "Bookworm")
    _ = await read_a_book(client, {"title": TITLE, "language": "en"})
    await sign_in(client, "Parent")

    response = await client.get(f"/accounts/{child.id}/reading-sessions/{UUID(int=999)}")

    assert (response.status_code, response.json()) == (404, {"code": "reading_session_unknown"})


@pytest.mark.requirement("SES-021", "API-001")
async def test_a_malformed_identifier_of_a_reading_session_is_refused(
    client: httpx.AsyncClient, child: Account, parent: Account
) -> None:
    await sign_in(client, parent.name)

    response = await client.get(f"/accounts/{child.id}/reading-sessions/a-fox")

    assert (response.status_code, response.json()) == (422, {"code": "request_malformed"})
