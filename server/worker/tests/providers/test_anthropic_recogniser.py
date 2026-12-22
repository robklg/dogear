"""The Anthropic recogniser, on a mock transport of the SDK's HTTP client."""

import base64
import json
from collections.abc import Callable
from typing import ClassVar

import httpx2
import pytest
from anthropic import DefaultAsyncHttpxClient
from pydantic import BaseModel, ConfigDict

from dogear_logs.lines import JsonLines
from dogear_worker.ports import ProviderUnavailable, Read
from dogear_worker.providers.anthropic_recogniser import (
    DEFAULT_PHOTO_MODEL,
    DEFAULT_TEXT_MODEL,
    PHOTO_TIMEOUT_SECONDS,
    TEXT_TIMEOUT_SECONDS,
    AnthropicRecogniser,
)

PHOTO = b"\xff\xd8\xff-the-photo-bytes"
PHOTO_BASE64 = base64.b64encode(PHOTO).decode()
TEXT = "the owls of quill"
ANSWER_TITLE = "A Tale of Three Owls"
ANSWER = {
    "title": ANSWER_TITLE,
    "author": "Ada Quill",
    "translator": "Eve Reed",
    "isbn": "9780306406157",
    "language": "en",
}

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


def recogniser_on(
    handler: Handler,
    photo_model: str = DEFAULT_PHOTO_MODEL,
    text_model: str = DEFAULT_TEXT_MODEL,
) -> AnthropicRecogniser:
    client = DefaultAsyncHttpxClient(transport=httpx2.MockTransport(handler))
    return AnthropicRecogniser(
        api_key="test-key", photo_model=photo_model, text_model=text_model, http_client=client
    )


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
    effort: str | None = None


class Thinking(BaseModel):
    type: str


class Sent(BaseModel):
    """A request as the test reads it. A field that the request must not have is not here."""

    model_config: ClassVar[ConfigDict] = ConfigDict(extra="allow")

    model: str
    max_tokens: int
    thinking: Thinking
    output_config: OutputConfig
    messages: list[Turn]


class Captured:
    def __init__(self, response: httpx2.Response) -> None:
        self.response: httpx2.Response = response
        self.requests: list[httpx2.Request] = []

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        return self.response

    @property
    def sent(self) -> Sent:
        (request,) = self.requests
        return Sent.model_validate_json(request.content)

    @property
    def keys(self) -> set[str]:
        return set(self.sent.model_extra or {})


async def test_a_photo_is_sent_as_an_image_block_to_the_photo_model() -> None:
    captured = Captured(message(json.dumps(ANSWER)))

    _ = await recogniser_on(captured, photo_model="model-a", text_model="model-b").read_photo(
        PHOTO, "image/png"
    )

    sent = captured.sent
    assert sent.model == "model-a"
    assert sent.max_tokens == 300
    assert sent.thinking.type == "disabled"
    assert sent.output_config.format.type == "json_schema"
    (turn,) = sent.messages
    image, instructions = turn.content
    assert image.type == "image"
    assert image.source == Source(type="base64", media_type="image/png", data=PHOTO_BASE64)
    assert instructions.type == "text"


async def test_a_text_is_sent_with_instructions_to_the_text_model() -> None:
    captured = Captured(message(json.dumps(ANSWER)))

    _ = await recogniser_on(captured, photo_model="model-a", text_model="model-b").read_text(TEXT)

    (turn,) = captured.sent.messages
    (block,) = turn.content
    assert captured.sent.model == "model-b"
    assert block.type == "text"
    assert block.text is not None
    assert TEXT in block.text


@pytest.mark.requirement("PRIV-002")
async def test_a_request_carries_no_identity() -> None:
    captured = Captured(message(json.dumps(ANSWER)))

    _ = await recogniser_on(captured).read_text(TEXT)

    assert not {"metadata", "user_profile_id", "workspace_id"} & captured.keys
    assert "x-request-id" not in captured.requests[0].headers


def test_the_default_models_are_sonnet_for_photos_and_haiku_for_text() -> None:
    assert DEFAULT_PHOTO_MODEL == "claude-sonnet-5-5"
    assert DEFAULT_TEXT_MODEL == "claude-haiku-5-5"


async def test_sonnet_5_5_is_not_sent_thinking_disabled_and_haiku_5_5_is() -> None:
    photo = Captured(message(json.dumps(ANSWER)))
    text = Captured(message(json.dumps(ANSWER)))

    _ = await recogniser_on(photo).read_photo(PHOTO, "image/jpeg")
    _ = await recogniser_on(text).read_text(TEXT)

    assert photo.sent.model == "claude-sonnet-5-5"
    assert photo.sent.thinking.type == "between_tools"
    assert photo.sent.output_config.effort == "low"
    assert text.sent.model == "claude-haiku-5-5"
    assert text.sent.thinking.type == "disabled"


@pytest.mark.parametrize(
    ("model", "thinking"),
    [
        ("claude-sonnet-5-5", "between_tools"),
        ("claude-sonnet-5-5-20261101", "between_tools"),
        ("claude-haiku-5-5", "disabled"),
        ("claude-haiku-5-5-20261101", "disabled"),
        ("claude-haiku-4-5", "disabled"),
        ("another-model", "disabled"),
    ],
)
async def test_thinking_follows_the_family_of_the_model_name(model: str, thinking: str) -> None:
    captured = Captured(message(json.dumps(ANSWER)))

    _ = await recogniser_on(captured, photo_model=model).read_photo(PHOTO, "image/jpeg")

    assert captured.sent.thinking.type == thinking


def test_the_worker_gives_up_on_a_photo_before_the_core_server_does() -> None:
    # The core server gives up at 20 s and the browser at 25 s; the worker is the first.
    assert PHOTO_TIMEOUT_SECONDS == 18.0


async def test_the_photo_instructions_ask_for_the_isbn_digits_the_author_and_the_translator() -> (
    None
):
    captured = Captured(message(json.dumps(ANSWER)))

    _ = await recogniser_on(captured).read_photo(PHOTO, "image/jpeg")

    (turn,) = captured.sent.messages
    text = turn.content[-1].text or ""
    for part in ("978", "979", "printed", "translator", "vertaald door", "übersetzt von"):
        assert part in text


async def test_a_parsed_answer_becomes_a_read_that_names_the_model() -> None:
    answer = await recogniser_on(Captured(message(json.dumps(ANSWER)))).read_photo(
        PHOTO, "image/jpeg"
    )

    assert answer == Read(
        title=ANSWER_TITLE,
        author="Ada Quill",
        translator="Eve Reed",
        isbn="9780306406157",
        language="en",
        model_id="model-served",
    )


async def test_a_part_that_the_model_leaves_out_is_missing_in_the_read() -> None:
    nothing = {"title": None, "author": None, "translator": None, "isbn": None, "language": None}

    answer = await recogniser_on(Captured(message(json.dumps(nothing)))).read_text(TEXT)

    assert answer == Read(
        title=None, author=None, translator=None, isbn=None, language=None, model_id="model-served"
    )


@pytest.mark.parametrize(
    ("path", "limit"), [("photo", PHOTO_TIMEOUT_SECONDS), ("text", TEXT_TIMEOUT_SECONDS)]
)
async def test_a_photo_gets_eighteen_seconds_and_a_text_five(path: str, limit: float) -> None:
    captured = Captured(message(json.dumps(ANSWER)))
    recogniser = recogniser_on(captured)

    _ = await (
        recogniser.read_photo(PHOTO, "image/jpeg")
        if path == "photo"
        else recogniser.read_text(TEXT)
    )

    assert captured.requests[0].extensions["timeout"]["read"] == limit


def raises(error: Exception) -> Handler:
    def handler(_request: httpx2.Request) -> httpx2.Response:
        raise error

    return handler


UNUSABLE: list[tuple[str, Handler]] = [
    ("a server fault", lambda _: httpx2.Response(500, json={"type": "error"})),
    ("an overload", lambda _: httpx2.Response(529, json={"type": "error"})),
    ("a timeout", raises(httpx2.ReadTimeout("slow"))),
    ("a lost connection", raises(httpx2.ConnectError("down"))),
    ("a refusal", lambda _: message(json.dumps(ANSWER), stop_reason="refusal")),
    ("a cut answer", lambda _: message('{"title": "A Tale', stop_reason="max_tokens")),
    ("an answer that is no JSON", lambda _: message("Sorry, I cannot say.")),
    ("an answer outside the schema", lambda _: message(json.dumps({"title": 5}))),
]


@pytest.mark.parametrize(
    "handler", [handler for _, handler in UNUSABLE], ids=[n for n, _ in UNUSABLE]
)
async def test_an_error_a_refusal_or_an_answer_outside_the_schema_is_unavailable(
    handler: Handler,
) -> None:
    recogniser = recogniser_on(handler)

    assert await recogniser.read_photo(PHOTO, "image/jpeg") == ProviderUnavailable()
    assert await recogniser.read_text(TEXT) == ProviderUnavailable()


@pytest.mark.requirement("PRIV-005")
@pytest.mark.requirement("PRIV-003")
@pytest.mark.parametrize(
    "handler", [handler for _, handler in UNUSABLE], ids=[n for n, _ in UNUSABLE]
)
async def test_no_log_line_holds_the_photo_the_text_or_the_answer(
    handler: Handler, caplog: pytest.LogCaptureFixture
) -> None:
    secret_answer = message(json.dumps({**ANSWER, "title": 5}))
    recognisers = [recogniser_on(handler), recogniser_on(lambda _: secret_answer)]

    with caplog.at_level("DEBUG"):
        for recogniser in recognisers:
            _ = await recogniser.read_photo(PHOTO, "image/jpeg")
            _ = await recogniser.read_text(TEXT)

    assert caplog.records
    lines = [JsonLines().format(record) + record.getMessage() for record in caplog.records]
    for line in lines:
        assert PHOTO_BASE64 not in line
        assert PHOTO.decode("latin-1") not in line
        assert TEXT not in line
        assert ANSWER_TITLE not in line
        assert "Ada Quill" not in line
        assert "Eve Reed" not in line


FAULTS: list[tuple[str, Handler, str]] = [
    ("a wrong key", lambda _: httpx2.Response(401, json={"type": "error"}), "ERROR"),
    ("an unknown model", lambda _: httpx2.Response(404, json={"type": "error"}), "ERROR"),
    ("a rejected parameter", lambda _: httpx2.Response(400, json={"type": "error"}), "ERROR"),
    ("a rate limit", lambda _: httpx2.Response(429, json={"type": "error"}), "WARNING"),
    ("a server fault", lambda _: httpx2.Response(500, json={"type": "error"}), "WARNING"),
    ("an overload", lambda _: httpx2.Response(529, json={"type": "error"}), "WARNING"),
    ("a timeout", raises(httpx2.ReadTimeout("slow")), "WARNING"),
]


@pytest.mark.parametrize(
    ("handler", "level"), [(h, lv) for _, h, lv in FAULTS], ids=[n for n, _, _ in FAULTS]
)
async def test_a_refused_request_is_an_error_and_an_outage_is_a_warning(
    handler: Handler, level: str, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level("DEBUG"):
        found = await recogniser_on(handler).read_text(TEXT)

    assert found == ProviderUnavailable()
    assert {record.levelname for record in caplog.records if record.name.startswith("dogear")} == {
        level
    }
