"""The words of an assessment, the hard words and the underlines over HTTP."""

import asyncio
import base64
import json
import logging
from dataclasses import replace
from datetime import timedelta

import httpx
import pytest

from dogear_adapters.worker_client import HttpAssessor, HttpHardWordFinder, HttpUnderlineFinder
from dogear_application.ports import AssessmentRequest, StoryRequest
from dogear_domain.assessment import QuestionDraft, WordDraft
from dogear_domain.language import Language
from dogear_domain.photo import Photo
from dogear_domain.rejection import Rejected
from dogear_logs.lines import JsonLines, line_of

LOGGER = "dogear_adapters.worker_client"
PHOTO = Photo(b"\xff\xd8\xff\xe0 a page", "image/jpeg")
PART = "The crow was pleased by the flattery of the fox."
ANSWER = {
    "misunderstandings": [],
    "missing": [],
    "basic_questions": [],
    "inferential_questions": [],
    "words": [
        {
            "word": "flattery",
            "explanation": "Nice words to get something.",
            "question": "What is flattery?",
            "options": ["nice words", "a cheese", "a song"],
            "answer": 0,
            "passage_quote": PART,
        }
    ],
    "model_id": "model-a",
    "rubric_version": "assessment-3",
}


def client(handler: httpx.MockTransport) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=handler, base_url="http://worker")


def answering(response: httpx.Response, sent: list[httpx.Request]) -> httpx.AsyncClient:
    def answer(request: httpx.Request) -> httpx.Response:
        sent.append(request)
        return response

    return client(httpx.MockTransport(answer))


def hard_words(worker: httpx.AsyncClient) -> HttpHardWordFinder:
    return HttpHardWordFinder(worker, time_limit=timedelta(seconds=5))


def underlines(worker: httpx.AsyncClient) -> HttpUnderlineFinder:
    return HttpUnderlineFinder(worker, time_limit=timedelta(seconds=5))


@pytest.mark.requirement("WORD-005")
async def test_the_worker_receives_the_words_and_its_entries_are_returned() -> None:
    sent: list[httpx.Request] = []
    assessor = HttpAssessor(
        answering(httpx.Response(200, json=ANSWER), sent), time_limit=timedelta(seconds=5)
    )
    request = AssessmentRequest(
        story=StoryRequest(Language("en"), [PART], [], absent_before=False),
        summary=None,
        own=Language("nl"),
        youngest=9,
        oldest=11,
        basic_questions=3,
        inferential_questions=0,
        words=("flattery",),
    )

    judgement = await assessor.assess(request)

    assert not isinstance(judgement, Rejected)
    question = QuestionDraft(
        "What is flattery?", ("nice words", "a cheese", "a song"), 0, PART, "word"
    )
    assert judgement.words == (WordDraft("flattery", "Nice words to get something.", question),)
    (asked,) = sent
    assert json.loads(asked.content)["words"] == ["flattery"]


@pytest.mark.requirement("WORD-017", "WORD-018")
async def test_general_words_and_entries_are_sent_and_the_general_drafts_returned() -> None:
    sent: list[httpx.Request] = []
    general = {
        "word": "quondam",
        "explanation": "Once so.",
        "question": "What is quondam?",
        "options": ["former", "a cheese", "a song"],
        "answer": 0,
    }
    body = ANSWER | {"general_words": [general]}
    assessor = HttpAssessor(
        answering(httpx.Response(200, json=body), sent), time_limit=timedelta(seconds=5)
    )
    story = StoryRequest(Language("en"), [PART], [], absent_before=False)
    plain = AssessmentRequest(story, None, Language("nl"), 9, 11, 3, 0)
    request = replace(plain, general_words=("quondam",), dictionary=(("quondam", "# Former."),))

    judgement = await assessor.assess(request)
    _ = await assessor.assess(plain)

    assert not isinstance(judgement, Rejected)
    question = QuestionDraft("What is quondam?", ("former", "a cheese", "a song"), 0, "", "word")
    assert judgement.general_words == (WordDraft("quondam", "Once so.", question),)
    (with_entries, without) = sent
    assert json.loads(with_entries.content)["general_words"] == ["quondam"]
    assert json.loads(with_entries.content)["dictionary"] == [
        {"word": "quondam", "text": "# Former."}
    ]
    assert b'"general_words"' not in without.content
    assert b'"dictionary"' not in without.content


@pytest.mark.requirement("WORD-006")
async def test_the_worker_receives_the_passage_and_the_ages() -> None:
    sent: list[httpx.Request] = []
    body = {"words": ["flattery"], "model_id": "m", "instructions_version": "hard-words-1"}
    finder = hard_words(answering(httpx.Response(200, json=body), sent))

    found = await finder.find(Language("en"), [PART, ""], 9, None)

    assert found == ["flattery"]
    (asked,) = sent
    assert asked.url.path == "/hard-words"
    assert json.loads(asked.content) == {
        "language": "en",
        "passage": [PART],
        "youngest": 9,
        "oldest": None,
    }


@pytest.mark.requirement("WORD-007")
async def test_the_worker_receives_the_photo_of_the_underlines() -> None:
    sent: list[httpx.Request] = []
    body = {"words": ["flattery"], "model_id": "m", "instructions_version": "underlines-1"}
    finder = underlines(answering(httpx.Response(200, json=body), sent))

    found = await finder.find(PHOTO)

    assert found == ["flattery"]
    (asked,) = sent
    assert asked.url.path == "/underlines"
    assert json.loads(asked.content) == {
        "photo": base64.b64encode(PHOTO.content).decode(),
        "media_type": "image/jpeg",
    }


@pytest.mark.requirement("WORD-006", "WORD-007", "PRIV-005")
@pytest.mark.parametrize(
    ("response", "level"),
    [
        (httpx.Response(503), "warning"),
        (httpx.Response(422, json={"code": "request_malformed"}), "error"),
        (httpx.Response(200, text=PART), "warning"),
    ],
)
async def test_an_outage_is_told_without_the_text_or_the_photo(
    response: httpx.Response, level: str, caplog: pytest.LogCaptureFixture
) -> None:
    sent: list[httpx.Request] = []

    hard = await hard_words(answering(response, sent)).find(Language("en"), [PART], 9, 11)
    underlined = await underlines(answering(response, sent)).find(PHOTO)

    assert (hard, underlined) == (
        Rejected("hard_words_unavailable"),
        Rejected("underlines_unavailable"),
    )
    records: list[logging.LogRecord] = [each for each in caplog.records if each.name == LOGGER]
    assert [line_of(each)["level"] for each in records] == [level, level]
    written = "".join(JsonLines().format(each) for each in records)
    assert PART not in written
    assert base64.b64encode(PHOTO.content).decode() not in written


@pytest.mark.requirement("WORD-006", "WORD-007")
async def test_a_worker_that_cannot_be_reached_or_answers_late_is_unavailable() -> None:
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    async def never(_request: httpx.Request) -> httpx.Response:
        _ = await asyncio.Event().wait()
        return httpx.Response(200)

    hasty = timedelta(milliseconds=1)
    for handler in (httpx.MockTransport(refuse), httpx.MockTransport(never)):
        hard = HttpHardWordFinder(client(handler), time_limit=hasty)
        under = HttpUnderlineFinder(client(handler), time_limit=hasty)

        assert await hard.find(Language("en"), [PART], 9, 11) == Rejected("hard_words_unavailable")
        assert await under.find(PHOTO) == Rejected("underlines_unavailable")
