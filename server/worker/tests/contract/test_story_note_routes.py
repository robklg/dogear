"""The story notes of the worker at its boundary: the worker contract over HTTP."""

import httpx
import pytest

from dogear_worker.app import (
    PAGE_READER_VARIABLE,
    STORY_NOTE_MODEL_VARIABLE,
    ConfigurationError,
    build_app,
    note_writer_from,
)
from dogear_worker.ports import NoteWriter
from dogear_worker.providers.anthropic_note_writer import AnthropicNoteWriter
from dogear_worker.providers.fixed import FixedProvider
from dogear_worker.providers.fixed_note_writer import FixedNoteWriter
from dogear_worker.providers.fixed_recogniser import FixedRecogniser
from dogear_worker.providers.no_note_writer import NoNoteWriter
from dogear_worker_contract.story_notes import (
    STORY_NOTES_PATH,
    StoryNotesRequest,
    StoryNotesResponse,
)

JSON = {"content-type": "application/json"}
REQUEST = StoryNotesRequest(
    language="en", passage=["The first owl woke."], earlier=[], absent_before=False
)


async def post(writer: NoteWriter, body: str) -> httpx.Response:
    app = build_app(FixedProvider(), FixedRecogniser(), note_writer=writer)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://worker.test") as client:
        return await client.post(STORY_NOTES_PATH, content=body, headers=JSON)


@pytest.mark.requirement("FOLLOW-009")
async def test_the_fixed_writer_answers_with_a_note_of_its_page() -> None:
    response = await post(FixedNoteWriter(), REQUEST.model_dump_json())

    assert response.status_code == httpx.codes.OK
    answer = StoryNotesResponse.model_validate_json(response.content)
    assert [event.quote for event in answer.notes.events] == ["The first owl woke"]
    assert answer.model_id == "fixed"


async def test_no_writer_is_unavailable() -> None:
    response = await post(NoNoteWriter(), REQUEST.model_dump_json())

    assert (response.status_code, response.json()) == (
        503,
        {"code": "story_note_writer_unavailable"},
    )


@pytest.mark.requirement("PRIV-002")
async def test_a_request_that_names_a_reader_is_refused() -> None:
    body = REQUEST.model_dump_json()[:-1] + ',"reader":"someone"}'

    response = await post(FixedNoteWriter(), body)

    assert (response.status_code, response.json()) == (422, {"code": "request_malformed"})


@pytest.mark.parametrize(
    ("name", "expected"),
    [("fixed", FixedNoteWriter), ("none", NoNoteWriter), ("anthropic", AnthropicNoteWriter)],
)
def test_the_page_reader_setting_chooses_the_writer(name: str, expected: type) -> None:
    writer = note_writer_from({PAGE_READER_VARIABLE: name, "ANTHROPIC_API_KEY": "test-key"})

    assert type(writer) is expected


def test_another_model_can_write() -> None:
    writer = note_writer_from(
        {
            PAGE_READER_VARIABLE: "anthropic",
            "ANTHROPIC_API_KEY": "test-key",
            STORY_NOTE_MODEL_VARIABLE: "another-model",
        }
    )

    assert isinstance(writer, AnthropicNoteWriter)
    assert writer.model == "another-model"


@pytest.mark.parametrize("environment", [{}, {PAGE_READER_VARIABLE: "anthropic"}])
def test_an_unknown_name_or_a_missing_key_refuses_to_start(environment: dict[str, str]) -> None:
    with pytest.raises(ConfigurationError):
        _ = note_writer_from(environment)
