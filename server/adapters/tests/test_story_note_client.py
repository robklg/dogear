"""The story note writer of the core server: the assessment worker over HTTP."""

import json
from datetime import timedelta

import httpx
import pytest

from dogear_adapters.worker_client import HttpStoryNoteWriter
from dogear_application.ports import StoryRequest, WrittenNotes
from dogear_domain.language import Language
from dogear_domain.reading import CharacterNote, EventNote, OpenQuestionNote
from dogear_domain.rejection import Rejected
from dogear_logs import request_id
from dogear_logs.lines import JsonLines

SENTENCE = "A sentence of the book."
EVENT = EventNote(what="Something happens", why="for a reason", quote=SENTENCE)
CHARACTER = CharacterNote(who="The fox", what="is sly", quote="sly")
QUESTION = OpenQuestionNote(question="Who wins?", quote="wins")
REQUEST = StoryRequest(
    language=Language("nl"),
    parts=[SENTENCE, "The end."],
    earlier=[[QUESTION, EVENT, CHARACTER]],
    absent_before=True,
)
EVENT_SENT = {"what": "Something happens", "why": "for a reason", "quote": SENTENCE}
CHARACTER_SENT = {"who": "The fox", "what": "is sly", "quote": "sly"}
QUESTION_SENT = {"question": "Who wins?", "quote": "wins"}
NOTES = {
    "events": [EVENT_SENT],
    "characters": [CHARACTER_SENT],
    "open_questions": [QUESTION_SENT],
}
ANSWER = {"notes": NOTES, "model_id": "m", "instructions_version": "story-notes-1"}


def writer(handler: httpx.MockTransport) -> HttpStoryNoteWriter:
    client = httpx.AsyncClient(transport=handler, base_url="http://worker")
    return HttpStoryNoteWriter(client, time_limit=timedelta(seconds=5))


@pytest.mark.requirement("PRIV-002")
async def test_the_worker_receives_the_passage_and_the_earlier_notes_and_nothing_else() -> None:
    requests: list[httpx.Request] = []

    def answer(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json=ANSWER)

    with request_id.fresh() as attempt:
        written = await writer(httpx.MockTransport(answer)).write(REQUEST)

    assert written == WrittenNotes(
        notes=[EVENT, CHARACTER, QUESTION], model="m", instructions="story-notes-1"
    )
    assert [(request.method, request.url.path) for request in requests] == [
        ("POST", "/story-notes")
    ]
    assert json.loads(requests[0].content) == {
        "language": "nl",
        "passage": [SENTENCE, "The end."],
        "earlier": [NOTES],
        "absent_before": True,
    }
    assert requests[0].headers["x-request-id"] == str(attempt)


@pytest.mark.requirement("PRIV-003")
@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(503, json={"code": "story_note_writer_unavailable"}),
        httpx.Response(500),
        httpx.Response(422, json={"code": "request_malformed"}),
        httpx.Response(200, json={"notes": SENTENCE}),
    ],
)
async def test_an_unusable_answer_means_unavailable_and_logs_no_text(
    response: httpx.Response, caplog: pytest.LogCaptureFixture
) -> None:
    written = await writer(httpx.MockTransport(lambda _: response)).write(REQUEST)

    assert written == Rejected("story_note_writer_unavailable")
    assert caplog.records
    assert all("A sentence" not in JsonLines().format(record) for record in caplog.records)


@pytest.mark.parametrize("error", [httpx.ConnectError("refused"), httpx.ReadTimeout("late")])
async def test_a_worker_that_cannot_be_reached_or_answers_late_is_unavailable(
    error: httpx.HTTPError,
) -> None:
    def fail(_: httpx.Request) -> httpx.Response:
        raise error

    written = await writer(httpx.MockTransport(fail)).write(REQUEST)

    assert written == Rejected("story_note_writer_unavailable")
