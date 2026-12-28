"""The reteller of the core server: the assessment worker over HTTP."""

import json
from datetime import timedelta

import httpx
import pytest

from dogear_adapters.worker_client import HttpReteller
from dogear_domain.language import Language
from dogear_domain.reading import CharacterNote, EventNote, Retelling
from dogear_domain.rejection import Rejected
from dogear_logs.lines import JsonLines

SENTENCE = "A sentence of the book."
EVENT = EventNote(what="Something happens", why="", quote=SENTENCE)
CHARACTER = CharacterNote(who="The fox", what="is sly", quote="sly")
ANSWER = {"text": "De vos is sluw.", "model_id": "m", "instructions_version": "retelling-1"}


def reteller(handler: httpx.MockTransport) -> HttpReteller:
    client = httpx.AsyncClient(transport=handler, base_url="http://worker")
    return HttpReteller(client, time_limit=timedelta(seconds=5))


@pytest.mark.requirement("PRIV-002")
async def test_the_worker_receives_the_notes_and_the_language_and_nothing_else() -> None:
    requests: list[httpx.Request] = []

    def answer(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json=ANSWER)

    told = await reteller(httpx.MockTransport(answer)).retell(Language("nl"), [EVENT, CHARACTER])

    assert told == Retelling(Language("nl"), "De vos is sluw.", "m", "retelling-1")
    assert [(request.method, request.url.path) for request in requests] == [("POST", "/retellings")]
    assert json.loads(requests[0].content) == {
        "language": "nl",
        "notes": {
            "events": [{"what": "Something happens", "why": "", "quote": SENTENCE}],
            "characters": [{"who": "The fox", "what": "is sly", "quote": "sly"}],
            "open_questions": [],
        },
    }


@pytest.mark.requirement("RETELL-005", "PRIV-002")
@pytest.mark.parametrize(
    ("ages", "sent"),
    [((9, 11), {"youngest": 9, "oldest": 11}), ((12, None), {"youngest": 12})],
)
async def test_the_worker_receives_the_ages_beside_the_notes_and_the_language(
    ages: tuple[int, int | None], sent: dict[str, int]
) -> None:
    requests: list[httpx.Request] = []

    def answer(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json=ANSWER)

    _ = await reteller(httpx.MockTransport(answer)).retell(Language("nl"), [EVENT], ages)

    assert json.loads(requests[0].content) == {
        "language": "nl",
        "notes": {
            "events": [{"what": "Something happens", "why": "", "quote": SENTENCE}],
            "characters": [],
            "open_questions": [],
        },
        **sent,
    }


@pytest.mark.requirement("PRIV-003")
@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(503, json={"code": "reteller_unavailable"}),
        httpx.Response(500),
        httpx.Response(422, json={"code": "request_malformed"}),
        httpx.Response(200, json={"text": SENTENCE}),
    ],
)
async def test_an_unusable_answer_means_unavailable_and_logs_no_text(
    response: httpx.Response, caplog: pytest.LogCaptureFixture
) -> None:
    transport = httpx.MockTransport(lambda _request: response)

    told = await reteller(transport).retell(Language("nl"), [EVENT])

    assert told == Rejected("retelling_unavailable")
    assert all(SENTENCE not in JsonLines().format(record) for record in caplog.records)


async def test_a_worker_that_cannot_be_reached_means_unavailable() -> None:
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    told = await reteller(httpx.MockTransport(refuse)).retell(Language("nl"), [EVENT])

    assert told == Rejected("retelling_unavailable")
