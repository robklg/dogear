"""The Anthropic story note writer, on a mock transport of the SDK's HTTP client."""

import json
from collections.abc import Callable
from typing import ClassVar

import httpx2
import pytest
from anthropic import DefaultAsyncHttpxClient
from pydantic import BaseModel, ConfigDict

from dogear_logs.lines import JsonLines
from dogear_worker.ports import BrokenOutput, NotesWritten, ProviderUnavailable
from dogear_worker.providers.anthropic_note_writer import AnthropicNoteWriter
from dogear_worker.story_note_instructions import DEFAULT_MODEL

SENTENCE = "The first owl woke before the others."
ANSWER = {
    "events": [{"what": "An owl wakes", "why": "", "quote": SENTENCE}],
    "characters": [],
    "open_questions": [],
}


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


def test_sonnet_writes_the_notes_unless_another_model_is_set() -> None:
    assert DEFAULT_MODEL == "claude-sonnet-5-6"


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


def writer_on(handler: Callable[[httpx2.Request], httpx2.Response]) -> AnthropicNoteWriter:
    client = DefaultAsyncHttpxClient(transport=httpx2.MockTransport(handler))
    return AnthropicNoteWriter(api_key="test-key", http_client=client)


async def write(writer: AnthropicNoteWriter) -> NotesWritten | BrokenOutput | ProviderUnavailable:
    return await writer.write_notes("Write notes.", f"<passage>\n{SENTENCE}\n</passage>")


async def test_the_instructions_and_the_material_are_sent_as_measured() -> None:
    requests: list[httpx2.Request] = []

    def answer(request: httpx2.Request) -> httpx2.Response:
        requests.append(request)
        return message(json.dumps(ANSWER))

    written = await write(writer_on(answer))

    assert isinstance(written, NotesWritten)
    assert written.model_id == "model-served"
    assert [event.quote for event in written.notes.events] == [SENTENCE]
    (request,) = requests
    sent = Sent.model_validate_json(request.content)
    assert (sent.model, sent.system) == (DEFAULT_MODEL, "Write notes.")
    assert (sent.output_config.effort, sent.output_config.format.type) == ("medium", "json_schema")
    assert "thinking" not in (sent.model_extra or {})


@pytest.mark.parametrize(
    ("response", "expected"),
    [
        (message("", "refusal"), ProviderUnavailable()),
        (message('{"events": [', "max_tokens"), BrokenOutput(("output: max_tokens",))),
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
    written = await write(writer_on(lambda _: response))

    assert written == expected
    assert all("first owl" not in JsonLines().format(record) for record in caplog.records)
