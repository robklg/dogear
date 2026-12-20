import json
import logging
from collections.abc import Awaitable, Callable, MutableMapping
from dataclasses import dataclass
from uuid import UUID

import httpx
import pytest

from dogear_logs.lines import JsonLines, line_of
from dogear_logs.requests import RequestLog

type Message = MutableMapping[str, object]
type Receive = Callable[[], Awaitable[Message]]
type Send = Callable[[Message], Awaitable[None]]

LOGGER = "dogear_logs.requests"
# Stands for what a person wrote: a title, a name, the text of a summary.
ENTERED = "a-fox-outwits-a-crow"
INTERNAL_SERVER_ERROR = 500


@dataclass(frozen=True, slots=True)
class Route:
    path: str


async def answer(send: Send, status: int) -> None:
    await send({"type": "http.response.start", "status": status, "headers": []})
    await send({"type": "http.response.body", "body": b"{}"})


async def app(scope: Message, _receive: Receive, send: Send) -> None:
    """Three routes: one answers, one raises, one raises after it began to answer."""
    path = scope["path"]
    if path == "/books/7":
        scope["route"] = Route("/books/{book_id}")
        await answer(send, 200)
    elif path == "/faulty":
        scope["route"] = Route("/faulty")
        raise RuntimeError(ENTERED)
    elif path == "/half":
        await send({"type": "http.response.start", "status": 200, "headers": []})
        raise RuntimeError(ENTERED)
    else:
        await answer(send, 404)


@pytest.fixture
def client() -> httpx.AsyncClient:
    transport = httpx.ASGITransport(app=RequestLog(app), raise_app_exceptions=False)
    return httpx.AsyncClient(transport=transport, base_url="https://dogear.test")


def request_lines(caplog: pytest.LogCaptureFixture) -> list[dict[str, object]]:
    return [line_of(record) for record in caplog.records if record.name == LOGGER]


@pytest.mark.requirement("LOG-001")
async def test_an_answered_request_leaves_one_line_with_the_id_that_the_answer_carries(
    client: httpx.AsyncClient, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.INFO):
        response = await client.get("/books/7")

    (line,) = request_lines(caplog)
    assert line["event"] == "request"
    assert line["level"] == "info"
    assert line["method"] == "GET"
    assert line["route"] == "/books/{book_id}"
    assert line["status"] == httpx.codes.OK
    assert isinstance(line["duration_ms"], int)
    assert line["request_id"] == UUID(response.headers["x-request-id"])


@pytest.mark.requirement("LOG-001")
async def test_each_request_gets_an_id_of_its_own(client: httpx.AsyncClient) -> None:
    first = await client.get("/books/7")
    second = await client.get("/books/7")

    assert first.headers["x-request-id"] != second.headers["x-request-id"]


SENT = UUID(int=303)


def accepting_client() -> httpx.AsyncClient:
    transport = httpx.ASGITransport(app=RequestLog(app, accepts_request_id=True))
    return httpx.AsyncClient(transport=transport, base_url="https://dogear.test")


@pytest.mark.requirement("LOG-002")
async def test_a_component_that_accepts_an_id_answers_and_logs_with_the_id_it_received(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.INFO):
        response = await accepting_client().get("/books/7", headers={"x-request-id": str(SENT)})

    (line,) = request_lines(caplog)
    assert line["request_id"] == SENT
    assert response.headers["x-request-id"] == str(SENT)


@pytest.mark.requirement("PRIV-003")
async def test_a_received_id_that_is_no_id_is_replaced(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.INFO):
        response = await accepting_client().get("/books/7", headers={"x-request-id": ENTERED})

    (record,) = [record for record in caplog.records if record.name == LOGGER]
    assert ENTERED not in JsonLines().format(record)
    assert UUID(response.headers["x-request-id"]) == line_of(record)["request_id"]


async def test_a_component_that_accepts_no_id_gives_the_request_an_id_of_its_own(
    client: httpx.AsyncClient,
) -> None:
    response = await client.get("/books/7", headers={"x-request-id": str(SENT)})

    assert response.headers["x-request-id"] != str(SENT)


@pytest.mark.requirement("PRIV-003")
async def test_the_line_of_a_request_holds_the_route_and_not_the_path(
    client: httpx.AsyncClient, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.INFO):
        response = await client.request("FOX", f"/{ENTERED}")

    assert response.status_code == httpx.codes.NOT_FOUND
    (record,) = [record for record in caplog.records if record.name == LOGGER]
    line = line_of(record)
    assert line["route"] is None
    assert line["method"] == "OTHER"
    assert ENTERED not in JsonLines().format(record)


@pytest.mark.requirement("API-002")
async def test_a_fault_is_answered_with_a_code_and_leaves_one_line_at_level_error(
    client: httpx.AsyncClient, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.INFO):
        response = await client.get("/faulty")

    assert response.status_code == INTERNAL_SERVER_ERROR
    assert response.json() == {"code": "internal_error"}
    (record,) = [record for record in caplog.records if record.name == LOGGER]
    text = JsonLines().format(record)
    assert ENTERED not in text
    assert json.loads(text)["fault"][0]["class"] == "RuntimeError"
    line = line_of(record)
    assert line["event"] == "request_failed"
    assert line["level"] == "error"
    assert line["route"] == "/faulty"
    assert line["status"] == INTERNAL_SERVER_ERROR
    assert line["request_id"] == UUID(response.headers["x-request-id"])


async def test_a_fault_after_the_answer_began_rises_and_leaves_its_line(
    caplog: pytest.LogCaptureFixture,
) -> None:
    transport = httpx.ASGITransport(app=RequestLog(app))
    async with httpx.AsyncClient(transport=transport, base_url="https://dogear.test") as client:
        with pytest.raises(RuntimeError):
            _ = await client.get("/half")

    (line,) = request_lines(caplog)
    assert line["event"] == "request_failed"


async def test_what_is_no_request_passes_through() -> None:
    seen: list[str] = []

    async def lifespan(scope: Message, _receive: Receive, _send: Send) -> None:
        seen.append(str(scope["type"]))

    async def receive() -> Message:
        return {}

    async def send(_message: Message) -> None:
        return

    await RequestLog(lifespan)({"type": "lifespan"}, receive, send)

    assert seen == ["lifespan"]
