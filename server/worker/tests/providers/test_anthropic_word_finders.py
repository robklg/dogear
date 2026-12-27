"""The Anthropic finders of words, on a mock transport of the SDK's HTTP client."""

import base64
import json
from collections.abc import Awaitable, Callable

import httpx2
import pytest
from anthropic import DefaultAsyncHttpxClient

from dogear_logs.lines import JsonLines
from dogear_worker import hard_word_instructions, underline_instructions
from dogear_worker.ports import BrokenOutput, ProviderUnavailable, WordsFound
from dogear_worker.providers.anthropic_hard_word_finder import (
    FORMAT as HARD_WORD_FORMAT,
)
from dogear_worker.providers.anthropic_hard_word_finder import AnthropicHardWordFinder
from dogear_worker.providers.anthropic_underline_finder import (
    FORMAT as UNDERLINE_FORMAT,
)
from dogear_worker.providers.anthropic_underline_finder import AnthropicUnderlineFinder

SENTENCE = "The crow was pleased by the flattery."
PHOTO = b"a photo"

Handler = Callable[[httpx2.Request], httpx2.Response]
Answer = WordsFound | BrokenOutput | ProviderUnavailable
Find = Callable[[Handler], Awaitable[Answer]]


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


def client(handler: Handler) -> DefaultAsyncHttpxClient:
    return DefaultAsyncHttpxClient(transport=httpx2.MockTransport(handler))


async def hard_words(handler: Handler) -> Answer:
    finder = AnthropicHardWordFinder(api_key="test-key", http_client=client(handler))
    return await finder.find_words("Find.", f"<passage>\n{SENTENCE}\n</passage>")


async def underlines(handler: Handler) -> Answer:
    finder = AnthropicUnderlineFinder(api_key="test-key", http_client=client(handler))
    return await finder.find_underlines(PHOTO, "image/jpeg")


FINDERS = pytest.mark.parametrize("find", [hard_words, underlines], ids=["hard", "underlines"])


@pytest.mark.requirement("WORD-010")
@FINDERS
async def test_the_words_name_the_model_that_served_them(find: Find) -> None:
    found = await find(lambda _: message(json.dumps({"words": ["flattery"]})))

    assert found == WordsFound(words=("flattery",), model_id="model-served")


async def test_the_photo_stands_first_and_the_instructions_after_it() -> None:
    sent: list[bytes] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        sent.append(request.content)
        return message(json.dumps({"words": []}))

    _ = await underlines(handler)

    data = base64.standard_b64encode(PHOTO).decode()
    image = {"type": "base64", "media_type": "image/jpeg", "data": data}
    assert json.loads(sent[0]) == {
        "model": underline_instructions.DEFAULT_MODEL,
        "max_tokens": underline_instructions.MAX_TOKENS,
        "output_config": {"effort": underline_instructions.EFFORT, "format": UNDERLINE_FORMAT},
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "image", "source": image},
                    {"type": "text", "text": underline_instructions.UNDERLINES},
                ],
            }
        ],
    }


async def test_hard_words_are_asked_of_the_passage() -> None:
    sent: list[bytes] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        sent.append(request.content)
        return message(json.dumps({"words": []}))

    _ = await hard_words(handler)

    assert json.loads(sent[0]) == {
        "model": hard_word_instructions.DEFAULT_MODEL,
        "max_tokens": hard_word_instructions.MAX_TOKENS,
        "system": "Find.",
        "output_config": {"effort": hard_word_instructions.EFFORT, "format": HARD_WORD_FORMAT},
        "messages": [{"role": "user", "content": f"<passage>\n{SENTENCE}\n</passage>"}],
    }


@pytest.mark.requirement("WORD-010")
@FINDERS
@pytest.mark.parametrize(
    ("response", "expected"),
    [
        (message("", "refusal"), ProviderUnavailable()),
        (message('{"words": ["', "max_tokens"), BrokenOutput(("output: max_tokens",))),
        (message(SENTENCE), BrokenOutput(("output: the JSON of the format",))),
        (httpx2.Response(400, json={"error": {"message": SENTENCE}}), ProviderUnavailable()),
        (httpx2.Response(529, json={"error": {"message": SENTENCE}}), ProviderUnavailable()),
    ],
    ids=["a refusal", "a cut answer", "no JSON", "a rejected request", "an outage"],
)
async def test_an_unusable_answer_logs_no_word(
    find: Find,
    response: httpx2.Response,
    expected: BrokenOutput | ProviderUnavailable,
    caplog: pytest.LogCaptureFixture,
) -> None:
    assert await find(lambda _: response) == expected
    assert all("flattery" not in JsonLines().format(record) for record in caplog.records)


async def test_a_photo_of_an_unknown_type_is_not_sent() -> None:
    finder = AnthropicUnderlineFinder(
        api_key="test-key", http_client=client(lambda _: message("never asked"))
    )

    assert await finder.find_underlines(PHOTO, "image/tiff") == ProviderUnavailable()
