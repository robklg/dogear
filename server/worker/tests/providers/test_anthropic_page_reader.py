"""The Anthropic page reader, on a mock transport of the SDK's HTTP client."""

import base64
import json
from collections.abc import Callable
from typing import ClassVar

import httpx2
import pytest
from anthropic import DefaultAsyncHttpxClient, transform_schema
from pydantic import BaseModel, ConfigDict, Field

from dogear_logs.lines import JsonLines
from dogear_worker.page_instructions import VERSION
from dogear_worker.page_reading import SECOND_LOOK_SECONDS, TIME_LIMIT_SECONDS, read_pages
from dogear_worker.ports import (
    BrokenOutput,
    LookedAgain,
    PageRead,
    PagesRead,
    ProviderUnavailable,
)
from dogear_worker.providers.anthropic_page_reader import (
    DEFAULT_PAGE_MODEL,
    SECOND_LOOK_TIMEOUT_SECONDS,
    TIMEOUT_SECONDS,
    AnthropicPageReader,
)
from dogear_worker.second_look_instructions import (
    EFFORT,
    MAX_TOKENS,
    MODEL,
    SecondLook,
    second_look_at,
)
from dogear_worker.second_look_instructions import VERSION as SECOND_LOOK_VERSION
from dogear_worker_contract.page_reading import PageReadingResponse
from dogear_worker_contract.raw_answer import RAW_ANSWER_MAX_LENGTH, RawAnswer

PHOTO = b"\xff\xd8\xff-the-photo-bytes"
PHOTO_BASE64 = base64.b64encode(PHOTO).decode()
SENTENCE = "The first owl woke before the others."
FIRST_PAGE = {"number": 12, "text": SENTENCE, "framing": "whole", "legibility": "clear"}
SECOND_PAGE = {"number": None, "text": "The end.", "framing": "clipped", "legibility": "poor"}
ANSWER = {"pages": [FIRST_PAGE, SECOND_PAGE]}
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


def reader_on(
    handler: Handler, model: str = DEFAULT_PAGE_MODEL, second_look_model: str | None = None
) -> AnthropicPageReader:
    client = DefaultAsyncHttpxClient(transport=httpx2.MockTransport(handler))
    return AnthropicPageReader(
        api_key="test-key", model=model, http_client=client, second_look_model=second_look_model
    )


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
    json_schema: dict[str, object] = Field(alias="schema")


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
        "holds only a picture",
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

    assert answer == PagesRead(
        pages=(
            PageRead(number=12, text=SENTENCE, framing="whole", legibility="clear"),
            PageRead(number=None, text="The end.", framing="clipped", legibility="poor"),
        ),
        model_id="model-served",
    )


@pytest.mark.requirement("SCAN-018")
async def test_the_model_is_asked_for_the_framing_and_the_legibility_of_each_page() -> None:
    captured = Captured(message(json.dumps(ANSWER)))

    _ = await read(reader_on(captured))

    sent = captured.requests[0].content.decode()
    assert '"enum":["whole","partial","clipped"]' in sent
    assert '"enum":["clear","partly","poor"]' in sent
    for value in ("whole", "partial", "clipped", "clear", "partly", "poor"):
        assert f"'{value}'" in captured.instructions


@pytest.mark.requirement("SCAN-006")
async def test_a_framing_outside_its_values_is_asked_again_naming_the_values() -> None:
    odd = {"pages": [{**FIRST_PAGE, "framing": "crooked"}]}
    captured = Captured(message(json.dumps(odd)), message(json.dumps(ANSWER)))

    answer = await read_pages(reader_on(captured), PHOTO, "image/jpeg", "nl")

    assert isinstance(answer, PageReadingResponse)
    assert "rules: framing: one of 'whole', 'partial' or 'clipped'" in captured.instructions
    assert "crooked" not in captured.instructions


@pytest.mark.requirement("SCAN-006")
async def test_a_page_without_its_judgement_is_asked_again_naming_what_is_missing() -> None:
    bare = {"pages": [{"number": 1, "text": SENTENCE}]}
    captured = Captured(message(json.dumps(bare)), message(json.dumps(ANSWER)))

    answer = await read_pages(reader_on(captured), PHOTO, "image/jpeg", "nl")

    assert isinstance(answer, PageReadingResponse)
    for rule in (
        "framing: one of 'whole', 'partial' or 'clipped'",
        "legibility: one of 'clear', 'partly' or 'poor'",
    ):
        assert rule in captured.instructions
    assert SENTENCE not in captured.instructions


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
        message(json.dumps({"pages": [{**FIRST_PAGE, "number": "one"}]})),
        message(json.dumps({"pages": [SENTENCE]})),
    ],
    ids=["cut off", "schema not enforced", "no JSON", "outside the schema", "no object"],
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


def raw(text: str, stop_reason: str = "end_turn", version: str = VERSION) -> RawAnswer:
    return RawAnswer(
        text=text,
        stop_reason=stop_reason,
        model_id="model-served",
        instructions_version=version,
    )


@pytest.mark.requirement("KEPT-003")
@pytest.mark.parametrize(
    ("text", "stop_reason", "outcome"),
    [
        (json.dumps(ANSWER), "end_turn", PagesRead),
        (SENTENCE, "end_turn", BrokenOutput),
        ('{"pages": [', "max_tokens", BrokenOutput),
        ("", "refusal", ProviderUnavailable),
    ],
    ids=["whole", "no JSON", "cut", "refused"],
)
async def test_each_answer_of_the_model_comes_with_its_raw_answer(
    text: str, stop_reason: str, outcome: type
) -> None:
    output = await read(reader_on(Captured(message(text, stop_reason))))

    assert type(output) is outcome
    assert output.raw == raw(text, stop_reason)


@pytest.mark.requirement("KEPT-003")
async def test_a_raw_answer_longer_than_its_bound_is_cut_and_the_answer_is_still_given() -> None:
    padded = json.dumps(ANSWER) + " " * RAW_ANSWER_MAX_LENGTH

    output = await read(reader_on(Captured(message(padded))))

    assert isinstance(output, PagesRead)
    assert output.raw == raw(padded[:RAW_ANSWER_MAX_LENGTH])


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


LOOKING = "model-looking"
CLEAR = {"page": "right", "top": "clear", "right": "clear", "bottom": "clear", "left": "clear"}


def looking_on(handler: Handler) -> AnthropicPageReader:
    return reader_on(handler, second_look_model=LOOKING)


async def look(reader: AnthropicPageReader) -> LookedAgain | BrokenOutput | ProviderUnavailable:
    return await reader.look_again(PHOTO, "image/jpeg", "right")


@pytest.mark.requirement("SCAN-062")
async def test_a_second_look_sends_the_photo_and_then_the_question() -> None:
    captured = Captured(message(json.dumps(CLEAR)))

    _ = await look(looking_on(captured))

    sent = captured.sent
    assert (sent.model, sent.max_tokens) == (LOOKING, MAX_TOKENS)
    assert sent.output_config.effort == EFFORT
    assert "system" not in (sent.model_extra or {})
    assert sent.output_config.format.type == "json_schema"
    assert sent.output_config.format.json_schema == transform_schema(SecondLook)
    (turn,) = sent.messages
    image, question = turn.content
    assert image.source == Source(type="base64", media_type="image/jpeg", data=PHOTO_BASE64)
    assert question.text == second_look_at("right")


@pytest.mark.requirement("SCAN-062")
@pytest.mark.parametrize(
    ("edges", "found"),
    [
        (CLEAR, LookedAgain(is_whole=True)),
        ({**CLEAR, "bottom": "unsure"}, LookedAgain(is_whole=False)),
        ({**CLEAR, "left": "cuts"}, LookedAgain(is_whole=False)),
    ],
    ids=["clear", "unsure", "cuts"],
)
async def test_a_second_look_says_whether_each_edge_is_clear(
    edges: dict[str, str], found: LookedAgain
) -> None:
    output = await look(looking_on(Captured(message(json.dumps(edges)))))

    assert output == found
    assert isinstance(output, LookedAgain)
    assert output.raw == raw(json.dumps(edges), version=SECOND_LOOK_VERSION)


@pytest.mark.requirement("SCAN-062")
async def test_without_a_model_no_second_look_is_asked(caplog: pytest.LogCaptureFixture) -> None:
    captured = Captured()

    with caplog.at_level("DEBUG", logger="dogear_worker"):
        output = await look(reader_on(captured))

    assert output == ProviderUnavailable()
    assert captured.requests == []
    assert caplog.records == []


@pytest.mark.requirement("SCAN-062")
def test_the_model_of_the_second_look_is_the_one_that_is_named_in_the_code() -> None:
    assert AnthropicPageReader(api_key="test-key").second_look_model == MODEL


@pytest.mark.requirement("SCAN-062")
async def test_a_clipped_page_with_four_clear_edges_is_read_as_whole() -> None:
    captured = Captured(message(json.dumps(ANSWER)), message(json.dumps(CLEAR)))

    answer = await read_pages(looking_on(captured), PHOTO, "image/jpeg", "nl")

    assert isinstance(answer, PageReadingResponse)
    assert [page.framing for page in answer.pages] == ["whole", "whole"]
    assert len(captured.requests) == 2
    assert captured.instructions == second_look_at("right")


@pytest.mark.requirement("SCAN-064")
@pytest.mark.parametrize(
    ("text", "stop_reason", "outcome"),
    [
        ("", "refusal", ProviderUnavailable),
        ('{"page": "right", "top": "cle', "max_tokens", BrokenOutput),
        (SENTENCE, "end_turn", BrokenOutput),
        (json.dumps({**CLEAR, "top": "fine"}), "end_turn", BrokenOutput),
        (json.dumps({**CLEAR, "why": SENTENCE}), "end_turn", BrokenOutput),
        (json.dumps({**CLEAR, "page": "left"}), "end_turn", BrokenOutput),
    ],
    ids=["refused", "cut", "no JSON", "another word", "extra field", "another page"],
)
async def test_an_unusable_second_look_comes_with_its_raw_answer(
    text: str, stop_reason: str, outcome: type, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level("DEBUG", logger="dogear_worker"):
        output = await look(looking_on(Captured(message(text, stop_reason))))

    assert isinstance(output, BrokenOutput | ProviderUnavailable)
    assert type(output) is outcome
    assert output.raw == raw(text, stop_reason, version=SECOND_LOOK_VERSION)
    for record in caplog.records:
        assert SENTENCE not in JsonLines().format(record) + record.getMessage()


@pytest.mark.requirement("SCAN-064")
@pytest.mark.parametrize(
    "fault",
    [answers(529), raises(httpx2.ConnectError("down"))],
    ids=["an overload", "a lost connection"],
)
async def test_a_second_look_without_an_answer_is_asked_once(fault: Handler) -> None:
    requests: list[httpx2.Request] = []

    def counted(request: httpx2.Request) -> httpx2.Response:
        requests.append(request)
        return fault(request)

    assert await look(looking_on(counted)) == ProviderUnavailable()
    assert len(requests) == 1


@pytest.mark.requirement("SCAN-064")
async def test_the_request_of_a_second_look_ends_within_its_time() -> None:
    captured = Captured(message(json.dumps(CLEAR)))

    _ = await look(looking_on(captured))

    assert captured.requests[0].extensions["timeout"]["read"] == SECOND_LOOK_TIMEOUT_SECONDS
    assert SECOND_LOOK_TIMEOUT_SECONDS <= SECOND_LOOK_SECONDS


async def test_a_second_look_at_a_photo_that_no_model_takes_is_not_sent() -> None:
    captured = Captured()

    output = await looking_on(captured).look_again(PHOTO, "image/gif", "only")

    assert output == ProviderUnavailable()
    assert captured.requests == []
