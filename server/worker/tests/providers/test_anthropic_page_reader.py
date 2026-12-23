"""The Anthropic page reader, on a mock transport of the SDK's HTTP client."""

import base64
import json
from collections.abc import Callable
from typing import ClassVar

import httpx2
import pytest
from anthropic import DefaultAsyncHttpxClient
from pydantic import BaseModel, ConfigDict

from dogear_logs.lines import JsonLines
from dogear_worker.page_reading import TIME_LIMIT_SECONDS, read_pages
from dogear_worker.ports import BrokenOutput, PagesRead, ProviderUnavailable
from dogear_worker.providers.anthropic_page_reader import (
    DEFAULT_PAGE_MODEL,
    TIMEOUT_SECONDS,
    AnthropicPageReader,
)
from dogear_worker_contract.page_reading import PageReadingResponse

PHOTO = b"\xff\xd8\xff-the-photo-bytes"
PHOTO_BASE64 = base64.b64encode(PHOTO).decode()
SENTENCE = "The first owl woke before the others."
ANSWER = {"pages": [{"number": 12, "text": SENTENCE}, {"number": None, "text": "The end."}]}
AT_ONCE = {"retry-after-ms": "1"}

type Handler = Callable[[httpx2.Request], httpx2.Response]


def message(text: str, stop_reason: str = "end_turn") -> httpx2.Response:
    body = {
        "id": "msg_1",
        "type": "message",
        "role": "assistant",
        "model": "model-served",
        "content": [{"type": "text", "text": text}],
        "stop_reason": stop_reason,
        "stop_sequence": None,
        "usage": {"input_tokens": 10, "output_tokens": 10},
    }
    return httpx2.Response(200, json=body)


def reader_on(handler: Handler, model: str = DEFAULT_PAGE_MODEL) -> AnthropicPageReader:
    client = DefaultAsyncHttpxClient(transport=httpx2.MockTransport(handler))
    return AnthropicPageReader(api_key="test-key", model=model, http_client=client)


async def read(reader: AnthropicPageReader) -> PagesRead | BrokenOutput | ProviderUnavailable:
    return await reader.read_pages(PHOTO, "image/jpeg", "nl", ())


class Source(BaseModel):
    type: str
    media_type: str
    data: str


class Block(BaseModel):
    type: str
    source: Source | None = None
    text: str | None = None


class Turn(BaseModel):
    role: str
    content: list[Block]


class Format(BaseModel):
    type: str


class OutputConfig(BaseModel):
    format: Format
    effort: str


class Sent(BaseModel):
    """A request as the test reads it. A field that the request must not have is not here."""

    model_config: ClassVar[ConfigDict] = ConfigDict(extra="allow")

    model: str
    max_tokens: int
    output_config: OutputConfig
    messages: list[Turn]


class Captured:
    def __init__(self, *responses: httpx2.Response) -> None:
        self.responses: list[httpx2.Response] = list(responses)
        self.requests: list[httpx2.Request] = []

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        return self.responses.pop(0)

    @property
    def sent(self) -> Sent:
        return Sent.model_validate_json(self.requests[-1].content)

    @property
    def instructions(self) -> str:
        (turn,) = self.sent.messages
        return turn.content[-1].text or ""


async def test_a_photo_is_sent_as_an_image_block_with_the_instructions() -> None:
    captured = Captured(message(json.dumps(ANSWER)))

    _ = await reader_on(captured, model="model-a").read_pages(PHOTO, "image/png", "nl", ())

    sent = captured.sent
    assert (sent.model, sent.max_tokens) == ("model-a", 8000)
    assert (sent.output_config.effort, sent.output_config.format.type) == ("low", "json_schema")
    # Without the field, a model thinks as much as the effort level asks.
    assert "thinking" not in (sent.model_extra or {})
    (turn,) = sent.messages
    image, instructions = turn.content
    assert image.source == Source(type="base64", media_type="image/png", data=PHOTO_BASE64)
    assert instructions.type == "text"


async def test_the_instructions_name_the_language_and_leave_out_neighbouring_pages() -> None:
    captured = Captured(message(json.dumps(ANSWER)))

    _ = await read(reader_on(captured))

    for part in (
        "ISO 639-1",
        "nl",
        "neighbouring page",
        "footnotes",
        "page number",
        "Never invent",
    ):
        assert part in captured.instructions
    assert "broke" not in captured.instructions


def test_the_default_model_is_haiku() -> None:
    assert DEFAULT_PAGE_MODEL == "claude-haiku-5-5"


@pytest.mark.requirement("PRIV-002")
async def test_a_request_carries_no_identity() -> None:
    captured = Captured(message(json.dumps(ANSWER)))

    _ = await read(reader_on(captured))

    assert not {"metadata", "user_profile_id", "workspace_id"} & set(
        captured.sent.model_extra or {}
    )
    assert "x-request-id" not in captured.requests[0].headers


async def test_the_pages_of_the_answer_are_read() -> None:
    answer = await read(reader_on(Captured(message(json.dumps(ANSWER)))))

    assert answer == PagesRead(pages=((12, SENTENCE), (None, "The end.")), model_id="model-served")


async def test_an_answer_without_a_page_is_read_as_no_page() -> None:
    answer = await read(reader_on(Captured(message(json.dumps({"pages": []})))))

    assert answer == PagesRead(pages=(), model_id="model-served")


@pytest.mark.requirement("SCAN-006")
@pytest.mark.parametrize(
    "response",
    [
        message('{"pages": [{"number": 1, "text": "The', stop_reason="max_tokens"),
        message(json.dumps(ANSWER), stop_reason="schema_enforcement_failed"),
        message("Sorry, I cannot say."),
        message(json.dumps({"pages": [{"number": "one", "text": SENTENCE}]})),
    ],
    ids=["cut off", "schema not enforced", "no JSON", "outside the schema"],
)
async def test_an_answer_that_is_not_in_the_format_is_asked_again_with_the_rule(
    response: httpx2.Response,
) -> None:
    captured = Captured(response, message(json.dumps(ANSWER)))

    answer = await read_pages(reader_on(captured), PHOTO, "image/jpeg", "nl")

    assert isinstance(answer, PageReadingResponse)
    assert len(captured.requests) == 2
    assert "broke these rules: output: " in captured.instructions
    assert SENTENCE not in captured.instructions


async def test_a_refusal_is_not_asked_again() -> None:
    captured = Captured(message("", stop_reason="refusal"))

    answer = await read_pages(reader_on(captured), PHOTO, "image/jpeg", "nl")

    assert answer == ProviderUnavailable()
    assert len(captured.requests) == 1


async def test_a_photo_in_a_format_that_no_model_takes_is_not_sent() -> None:
    captured = Captured()

    answer = await reader_on(captured).read_pages(PHOTO, "image/gif", "nl", ())

    assert answer == ProviderUnavailable()
    assert captured.requests == []


async def test_a_request_gets_twenty_seconds_and_fits_twice_in_the_time_of_a_photo() -> None:
    captured = Captured(message(json.dumps(ANSWER)))

    _ = await read(reader_on(captured))

    assert captured.requests[0].extensions["timeout"]["read"] == TIMEOUT_SECONDS == 20.0
    assert 2 * TIMEOUT_SECONDS < TIME_LIMIT_SECONDS


@pytest.mark.parametrize("status", [429, 500, 529])
async def test_a_busy_moment_of_the_service_is_tried_once_more(status: int) -> None:
    busy = httpx2.Response(status, headers=AT_ONCE, json={"type": "error"})
    captured = Captured(busy, message(json.dumps(ANSWER)))

    answer = await read(reader_on(captured))

    assert isinstance(answer, PagesRead)
    assert len(captured.requests) == 2


def answers(status: int) -> Handler:
    def handler(_request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(status, headers=AT_ONCE, json={"type": "error"})

    return handler


def raises(error: Exception) -> Handler:
    def handler(_request: httpx2.Request) -> httpx2.Response:
        raise error

    return handler


FAULTS: list[tuple[str, Handler, str]] = [
    ("a wrong key", answers(401), "ERROR"),
    ("an unknown model", answers(404), "ERROR"),
    ("a rejected parameter", answers(400), "ERROR"),
    ("a rate limit", answers(429), "WARNING"),
    ("a server fault", answers(500), "WARNING"),
    ("an overload", answers(529), "WARNING"),
    ("a timeout", raises(httpx2.ReadTimeout("slow")), "WARNING"),
    ("a lost connection", raises(httpx2.ConnectError("down")), "WARNING"),
]


@pytest.mark.parametrize(
    ("handler", "level"),
    [(handler, level) for _, handler, level in FAULTS],
    ids=[name for name, _, _ in FAULTS],
)
async def test_a_service_that_gives_no_answer_is_unavailable_and_told_once(
    handler: Handler, level: str, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level("WARNING"):
        answer = await read(reader_on(handler))

    assert answer == ProviderUnavailable()
    assert [record.levelname for record in caplog.records] == [level]


@pytest.mark.requirement("PRIV-005")
@pytest.mark.requirement("PRIV-003")
@pytest.mark.parametrize(
    "response",
    [
        message(json.dumps(ANSWER)),
        message(json.dumps(ANSWER), stop_reason="refusal"),
        message(json.dumps(ANSWER), stop_reason="max_tokens"),
        message(SENTENCE),
        httpx2.Response(400, json={"type": "error", "error": {"message": SENTENCE}}),
    ],
    ids=["read", "refused", "cut off", "no JSON", "rejected"],
)
async def test_no_log_line_holds_the_photo_or_the_text_of_a_page(
    response: httpx2.Response, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level("DEBUG"):
        _ = await read_pages(reader_on(lambda _: response), PHOTO, "image/jpeg", "nl")

    lines = [JsonLines().format(record) + record.getMessage() for record in caplog.records]
    for line in lines:
        assert PHOTO_BASE64 not in line
        assert SENTENCE not in line
