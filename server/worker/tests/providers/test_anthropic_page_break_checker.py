"""The Anthropic page break checker, on a mock transport of the SDK's HTTP client."""

from collections.abc import Callable
from typing import ClassVar

import httpx2
import pytest
from anthropic import DefaultAsyncHttpxClient
from pydantic import BaseModel, ConfigDict

from dogear_logs.lines import JsonLines
from dogear_worker.page_break_instructions import DEFAULT_MODEL
from dogear_worker.ports import BreakChecked, BrokenOutput, ProviderUnavailable
from dogear_worker.providers.anthropic_page_break_checker import AnthropicPageBreakChecker

SENTENCE = "The first owl woke before the others."


class Format(BaseModel):
    type: str


class OutputConfig(BaseModel):
    format: Format
    effort: str


class Sent(BaseModel):
    """A request as the test reads it."""

    model_config: ClassVar[ConfigDict] = ConfigDict(extra="allow")

    model: str
    system: str
    output_config: OutputConfig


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


async def check(
    handler: Callable[[httpx2.Request], httpx2.Response],
) -> BreakChecked | BrokenOutput | ProviderUnavailable:
    client = DefaultAsyncHttpxClient(transport=httpx2.MockTransport(handler))
    checker = AnthropicPageBreakChecker(api_key="test-key", http_client=client)
    return await checker.check_break("Judge it.", f"<first_page>\n{SENTENCE}\n</first_page>")


async def test_the_question_is_sent_as_measured() -> None:
    requests: list[httpx2.Request] = []

    def answer(request: httpx2.Request) -> httpx2.Response:
        requests.append(request)
        return message('{"answer": "does_not"}')

    assert await check(answer) == BreakChecked(answer="does_not", model_id="model-served")
    (request,) = requests
    sent = Sent.model_validate_json(request.content)
    assert (sent.model, sent.system) == (DEFAULT_MODEL, "Judge it.")
    assert DEFAULT_MODEL == "claude-sonnet-5-6"
    assert (sent.output_config.effort, sent.output_config.format.type) == ("low", "json_schema")
    assert "thinking" not in (sent.model_extra or {})


@pytest.mark.parametrize(
    ("response", "expected"),
    [
        (message("", "refusal"), ProviderUnavailable()),
        (message('{"answer"', "max_tokens"), BrokenOutput(("output: max_tokens",))),
        (message(SENTENCE), BrokenOutput(("output: the JSON of the format",))),
        (message('{"answer": "maybe"}'), BrokenOutput(("output: the JSON of the format",))),
        (httpx2.Response(400, json={"error": {"message": SENTENCE}}), ProviderUnavailable()),
    ],
    ids=["a refusal", "a cut answer", "no JSON", "another answer", "a rejected request"],
)
async def test_an_unusable_answer_logs_no_text(
    response: httpx2.Response,
    expected: BrokenOutput | ProviderUnavailable,
    caplog: pytest.LogCaptureFixture,
) -> None:
    assert await check(lambda _: response) == expected
    assert all("first owl" not in JsonLines().format(record) for record in caplog.records)
