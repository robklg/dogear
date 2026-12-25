"""The Anthropic reteller, on a mock transport of the SDK's HTTP client."""

import json
from collections.abc import Callable

import httpx2
import pytest
from anthropic import DefaultAsyncHttpxClient

from dogear_logs.lines import JsonLines
from dogear_worker.ports import BrokenOutput, ProviderUnavailable, Told
from dogear_worker.providers.anthropic_reteller import AnthropicReteller

SENTENCE = "The first owl woke before the others."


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


async def tell(
    handler: Callable[[httpx2.Request], httpx2.Response],
) -> Told | BrokenOutput | ProviderUnavailable:
    client = DefaultAsyncHttpxClient(transport=httpx2.MockTransport(handler))
    reteller = AnthropicReteller(api_key="test-key", http_client=client)
    return await reteller.retell("Retell.", f"<notes>\n{SENTENCE}\n</notes>")


async def test_the_answer_names_the_model_that_served_it() -> None:
    told = await tell(lambda _: message(json.dumps({"text": "An owl woke."})))

    assert told == Told(text="An owl woke.", model_id="model-served")


@pytest.mark.parametrize(
    ("response", "expected"),
    [
        (message("", "refusal"), ProviderUnavailable()),
        (message('{"text": "An', "max_tokens"), BrokenOutput(("output: max_tokens",))),
        (message(SENTENCE), BrokenOutput(("output: the JSON of the format",))),
        (httpx2.Response(400, json={"error": {"message": SENTENCE}}), ProviderUnavailable()),
    ],
    ids=["a refusal", "a cut answer", "no JSON", "a rejected request"],
)
async def test_an_unusable_answer_logs_no_text(
    response: httpx2.Response,
    expected: BrokenOutput | ProviderUnavailable,
    caplog: pytest.LogCaptureFixture,
) -> None:
    assert await tell(lambda _: response) == expected
    assert all("first owl" not in JsonLines().format(record) for record in caplog.records)
