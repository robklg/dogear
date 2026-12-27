"""The Anthropic adapter, on a mock transport of the SDK's HTTP client."""

import json
from collections.abc import Callable
from dataclasses import replace
from typing import ClassVar

import httpx2
import pytest
from anthropic import DefaultAsyncHttpxClient
from pydantic import BaseModel, ConfigDict

from evals.anthropic_model import AnthropicModel
from evals.instructions import CheckAnswer
from evals.models import Reply, Request, Status

REQUEST = Request("claude-opus-5-6", "medium", "Check it.", "the passage", CheckAnswer, 8000)
AT_ONCE = {"retry-after-ms": "1"}

type Handler = Callable[[httpx2.Request], httpx2.Response]


def message(
    text: str = "{}", stop_reason: str = "end_turn", model: str = REQUEST.model
) -> httpx2.Response:
    body = {
        "id": "msg_1",
        "type": "message",
        "role": "assistant",
        "model": model,
        "content": [{"type": "text", "text": text}],
        "stop_reason": stop_reason,
        "stop_sequence": None,
        "usage": {"input_tokens": 12, "output_tokens": 34},
    }
    return httpx2.Response(200, json=body)


async def ask(handler: Handler) -> Reply:
    client = DefaultAsyncHttpxClient(transport=httpx2.MockTransport(handler))
    return await AnthropicModel("test-key", http_client=client).ask(REQUEST)


class Sent(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="allow")

    model: str
    max_tokens: int
    system: str
    messages: list[dict[str, str]]
    output_config: dict[str, object]


async def test_a_request_holds_the_instructions_the_content_and_the_format() -> None:
    requests: list[httpx2.Request] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        requests.append(request)
        return message('{"a": 1}')

    reply = await ask(handler)

    sent = Sent.model_validate_json(requests[0].content)
    assert (sent.model, sent.max_tokens, sent.system) == (REQUEST.model, 8000, "Check it.")
    assert sent.messages == [{"role": "user", "content": "the passage"}]
    assert sent.output_config["effort"] == "medium"
    assert "misunderstandings" in json.dumps(sent.output_config["format"])
    assert "thinking" not in (sent.model_extra or {})
    assert reply == Reply("ok", '{"a": 1}', REQUEST.model, "end_turn", 12, 34)


class SentPhoto(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="allow")

    messages: list[dict[str, object]]


async def test_a_photo_is_sent_first_with_the_text_after_it_and_no_system_text() -> None:
    requests: list[httpx2.Request] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        requests.append(request)
        return message()

    client = DefaultAsyncHttpxClient(transport=httpx2.MockTransport(handler))
    request = replace(
        REQUEST, instructions="", content="Find it.", image=b"a photo", media_type="image/png"
    )

    _ = await AnthropicModel("test-key", http_client=client).ask(request)

    sent = SentPhoto.model_validate_json(requests[0].content)
    assert "system" not in (sent.model_extra or {})
    assert sent.messages == [
        {
            "role": "user",
            "content": [
                {
                    "type": "image",
                    "source": {"type": "base64", "media_type": "image/png", "data": "YSBwaG90bw=="},
                },
                {"type": "text", "text": "Find it."},
            ],
        }
    ]


@pytest.mark.requirement("EVAL-002")
@pytest.mark.parametrize(
    ("response", "status"),
    [
        (message(stop_reason="refusal"), "refused"),
        (message(stop_reason="max_tokens"), "cut"),
        (message(stop_reason="schema_enforcement_failed"), "malformed"),
        (message(model="claude-opus-4-8"), "other_model"),
        (httpx2.Response(529, headers=AT_ONCE, json={"type": "error"}), "service_error"),
    ],
)
async def test_an_answer_that_is_none_has_its_status(
    response: httpx2.Response, status: Status
) -> None:
    assert (await ask(lambda _: response)).status == status


@pytest.mark.requirement("EVAL-002")
@pytest.mark.requirement("EVAL-001")
@pytest.mark.parametrize(
    ("error", "status"),
    [
        (httpx2.ReadTimeout("slow"), "timed_out"),
        (httpx2.ReadError("gone"), "timed_out"),
        (httpx2.ConnectError("down"), "service_error"),
        (httpx2.ConnectTimeout("down"), "service_error"),
    ],
    ids=["no answer in time", "lost after sending", "never sent", "never connected"],
)
async def test_only_a_request_that_may_have_arrived_is_timed_out(
    error: Exception, status: Status
) -> None:
    sent: list[httpx2.Request] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        sent.append(request)
        raise error

    assert (await ask(handler)).status == status
    # The session counts each request, so the SDK sends it once.
    assert len(sent) == 1


@pytest.mark.parametrize(("code", "status"), [(408, "service_error"), (409, "service_error")])
async def test_a_passing_fault_of_the_service_is_no_rejection(code: int, status: Status) -> None:
    response = httpx2.Response(code, headers=AT_ONCE, json={"type": "error"})

    assert (await ask(lambda _: response)).status == status


@pytest.mark.parametrize(
    ("body", "said"),
    [
        (
            {"type": "error", "error": {"type": "invalid_request_error", "message": "No credit."}},
            "HTTP 400: No credit.",
        ),
        ({"type": "error"}, "HTTP 400"),
    ],
    ids=["with a reason", "without one"],
)
async def test_a_request_that_the_service_rejects_says_why(
    body: dict[str, object], said: str
) -> None:
    reply = await ask(lambda _: httpx2.Response(400, json=body))

    assert (reply.status, reply.stop_reason) == ("rejected", said)
