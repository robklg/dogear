import asyncio
import base64
import json
import logging
from dataclasses import replace
from datetime import timedelta

import httpx
import pytest
from pydantic import ValidationError

from dogear_adapters.worker_client import HttpAssessor, HttpRecogniser
from dogear_application.ports import AssessmentRequest, Judgement, StoryRequest
from dogear_domain import reading
from dogear_domain.assessment import Finding, QuestionDraft
from dogear_domain.books import Author, BookTitle, Recognition, SearchText
from dogear_domain.language import Language
from dogear_domain.photo import Photo
from dogear_domain.reading import SummaryText
from dogear_domain.rejection import Rejected
from dogear_logs import request_id
from dogear_logs.lines import JsonLines, line_of
from dogear_worker_contract import assessment as contract

LOGGER = "dogear_adapters.worker_client"
TEXT = SummaryText("A fox outwits a crow.")
REQUEST = AssessmentRequest(
    story=StoryRequest(Language("en"), ["The fox sat.", ""], [], absent_before=False),
    summary=TEXT,
    own=Language("nl"),
    youngest=9,
    oldest=11,
    basic_questions=3,
    inferential_questions=2,
)
ANSWER = {
    "misunderstandings": [
        {"explanation": "No crow.", "summary_quote": "a crow", "passage_quote": ""}
    ],
    "missing": [{"what": "The sitting.", "passage_quote": "fox sat"}],
    "basic_questions": [
        {
            "question": "Who sat?",
            "options": ["a fox", "a crow", "a hen"],
            "answer": 0,
            "passage_quote": "The fox sat",
        }
    ],
    "inferential_questions": [
        {
            "question": "Why sit?",
            "options": ["to rest", "to sing", "to hide"],
            "answer": 0,
            "passage_quote": "fox sat",
        }
    ],
    "model_id": "model-a",
    "rubric_version": "assessment-2",
}


def assessor(handler: httpx.MockTransport) -> HttpAssessor:
    client = httpx.AsyncClient(transport=handler, base_url="http://worker")
    return HttpAssessor(client, time_limit=timedelta(seconds=5))


async def test_the_worker_receives_the_summary_and_its_answer_is_returned() -> None:
    requests: list[httpx.Request] = []

    def answer(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json=ANSWER)

    judgement = await assessor(httpx.MockTransport(answer)).assess(REQUEST)

    assert judgement == Judgement(
        findings=[
            Finding("misunderstanding", "No crow.", "a crow", ""),
            Finding("missing", "The sitting.", "", "fox sat"),
        ],
        questions=[
            QuestionDraft("Who sat?", ("a fox", "a crow", "a hen"), 0, "The fox sat"),
            QuestionDraft(
                "Why sit?", ("to rest", "to sing", "to hide"), 0, "fox sat", kind="inferential"
            ),
        ],
        model="model-a",
        rubric="assessment-2",
    )
    assert [(request.method, request.url.path) for request in requests] == [
        ("POST", "/assessments")
    ]
    assert json.loads(requests[0].content) == {
        "language": "en",
        "passage": ["The fox sat."],
        "earlier": [],
        "absent_before": False,
        "summary": TEXT,
        "own_language": "nl",
        "youngest": 9,
        "oldest": 11,
        "basic_questions": 3,
        "inferential_questions": 2,
    }


@pytest.mark.requirement("LOG-002")
async def test_the_worker_receives_the_id_of_the_attempt() -> None:
    requests: list[httpx.Request] = []

    def answer(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json=ANSWER)

    with request_id.fresh() as attempt:
        _ = await assessor(httpx.MockTransport(answer)).assess(REQUEST)

    assert [request.headers["x-request-id"] for request in requests] == [str(attempt)]


def records(caplog: pytest.LogCaptureFixture) -> list[logging.LogRecord]:
    return [record for record in caplog.records if record.name == LOGGER]


@pytest.mark.requirement("ASM-003")
@pytest.mark.parametrize(
    ("response", "reason"),
    [
        (httpx.Response(503), "status"),
        (
            httpx.Response(
                200, json={"basic_questions": [], "model_id": "m", "rubric_version": "r"}
            ),
            "answer_outside_contract",
        ),
        (httpx.Response(200, text="not json"), "answer_outside_contract"),
    ],
)
async def test_an_unusable_answer_means_the_worker_is_unavailable(
    response: httpx.Response, reason: str, caplog: pytest.LogCaptureFixture
) -> None:
    judgement = await assessor(httpx.MockTransport(lambda _: response)).assess(REQUEST)

    assert judgement == Rejected("assessor_unavailable")
    (record,) = records(caplog)
    assert line_of(record)["event"] == "assessment_worker_gave_no_answer"
    assert line_of(record)["level"] == "warning"
    assert line_of(record)["reason"] == reason
    assert TEXT not in JsonLines().format(record)


async def test_the_line_of_an_error_status_holds_the_status(
    caplog: pytest.LogCaptureFixture,
) -> None:
    _ = await assessor(httpx.MockTransport(lambda _: httpx.Response(503))).assess(REQUEST)

    (record,) = records(caplog)
    assert line_of(record)["status"] == httpx.codes.SERVICE_UNAVAILABLE


@pytest.mark.requirement("ASM-003")
async def test_a_worker_that_cannot_be_reached_is_unavailable(
    caplog: pytest.LogCaptureFixture,
) -> None:
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    judgement = await assessor(httpx.MockTransport(refuse)).assess(REQUEST)

    assert judgement == Rejected("assessor_unavailable")
    (record,) = records(caplog)
    assert line_of(record)["level"] == "warning"
    assert line_of(record)["reason"] == "unreachable"


@pytest.mark.requirement("ASM-003")
async def test_a_worker_that_answers_too_late_for_one_phase_is_unavailable(
    caplog: pytest.LogCaptureFixture,
) -> None:
    def stall(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("no data", request=request)

    judgement = await assessor(httpx.MockTransport(stall)).assess(REQUEST)

    assert judgement == Rejected("assessor_unavailable")
    (record,) = records(caplog)
    assert line_of(record)["reason"] == "timeout"


@pytest.mark.requirement("ASM-003")
async def test_the_whole_question_has_one_time_limit(caplog: pytest.LogCaptureFixture) -> None:
    async def never(_request: httpx.Request) -> httpx.Response:
        _ = await asyncio.Event().wait()
        return httpx.Response(200, json=ANSWER)

    client = httpx.AsyncClient(transport=httpx.MockTransport(never), base_url="http://worker")
    hasty = HttpAssessor(client, time_limit=timedelta(milliseconds=1))

    judgement = await hasty.assess(REQUEST)

    assert judgement == Rejected("assessor_unavailable")
    (record,) = records(caplog)
    assert line_of(record)["reason"] == "timeout"


@pytest.mark.requirement("ASM-003")
async def test_a_request_that_the_worker_refuses_is_a_fault_and_the_assessment_waits(
    caplog: pytest.LogCaptureFixture,
) -> None:
    judgement = await assessor(httpx.MockTransport(lambda _: httpx.Response(422))).assess(REQUEST)

    assert judgement == Rejected("assessor_unavailable")
    (record,) = records(caplog)
    line = line_of(record)
    assert line["event"] == "assessment_worker_refused_request"
    assert line["level"] == "error"
    assert line["status"] == httpx.codes.UNPROCESSABLE_ENTITY
    assert TEXT not in JsonLines().format(record)


async def test_a_summary_outside_the_worker_contract_is_a_fault() -> None:
    too_long = SummaryText("a" * (contract.SUMMARY_MAX_LENGTH + 1))
    request = replace(REQUEST, summary=too_long)

    with pytest.raises(ValidationError):
        _ = await assessor(httpx.MockTransport(lambda _: httpx.Response(200))).assess(request)


def test_the_worker_accepts_every_summary_that_the_domain_accepts() -> None:
    assert reading.SUMMARY_MAX_LENGTH <= contract.SUMMARY_MAX_LENGTH


@pytest.mark.requirement("ASM-003")
@pytest.mark.parametrize(
    ("status", "code", "event"),
    [
        (422, "request_malformed", "assessment_worker_refused_request"),
        (404, "path_unknown", "assessment_worker_refused_request"),
        (503, "llm_provider_unavailable", "assessment_worker_gave_no_answer"),
    ],
)
async def test_the_line_of_a_refusal_holds_the_code_of_the_worker(
    status: int, code: str, event: str, caplog: pytest.LogCaptureFixture
) -> None:
    refusal = httpx.Response(status, json={"code": code})

    judgement = await assessor(httpx.MockTransport(lambda _: refusal)).assess(REQUEST)

    assert judgement == Rejected("assessor_unavailable")
    (record,) = records(caplog)
    assert line_of(record)["event"] == event
    assert line_of(record)["problem"] == code


async def test_the_line_of_a_refusal_without_a_code_of_the_worker_holds_none(
    caplog: pytest.LogCaptureFixture,
) -> None:
    refusal = httpx.Response(502, text="Bad Gateway")

    _ = await assessor(httpx.MockTransport(lambda _: refusal)).assess(REQUEST)

    (record,) = records(caplog)
    assert line_of(record)["problem"] is None


READER_LOGGER = "dogear_adapters.worker_client"
PHOTO = Photo(content=b"\xff\xd8\xff\xe0 a distinctive photo", media_type="image/jpeg")
SEARCH = SearchText("a distinctive tale by quill")
READ = {
    "title": "A Tale of Three Owls",
    "author": "Ada Quill",
    "translator": " Eve Reed ",
    "isbn": "0-306-40615-2",
    "language": "EN",
    "model_id": "model-a",
}
OWLS = Recognition(
    title=BookTitle("A Tale of Three Owls"),
    author=Author("Ada Quill"),
    isbn="0306406152",
    language=Language("en"),
    translator=Author("Eve Reed"),
)


def recogniser(
    handler: httpx.MockTransport, photo_limit: float = 5, text_limit: float = 5
) -> HttpRecogniser:
    client = httpx.AsyncClient(transport=handler, base_url="http://worker")
    return HttpRecogniser(
        client,
        photo_time_limit=timedelta(seconds=photo_limit),
        text_time_limit=timedelta(seconds=text_limit),
    )


@pytest.mark.requirement("BOOK-010")
async def test_the_worker_receives_the_photo_as_base64_and_its_media_type() -> None:
    requests: list[httpx.Request] = []

    def answer(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json=READ)

    with request_id.fresh() as attempt:
        found = await recogniser(httpx.MockTransport(answer)).read_photo(PHOTO)

    assert found == OWLS
    assert [(request.method, request.url.path) for request in requests] == [
        ("POST", "/photo-recognitions")
    ]
    assert json.loads(requests[0].content) == {
        "photo": base64.b64encode(PHOTO.content).decode(),
        "media_type": "image/jpeg",
    }
    assert requests[0].headers["x-request-id"] == str(attempt)


@pytest.mark.requirement("BOOK-011")
async def test_the_worker_receives_the_text() -> None:
    requests: list[httpx.Request] = []

    def answer(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json=READ)

    with request_id.fresh() as attempt:
        found = await recogniser(httpx.MockTransport(answer)).read_text(SEARCH)

    assert found == OWLS
    assert [request.url.path for request in requests] == ["/text-recognitions"]
    assert json.loads(requests[0].content) == {"text": SEARCH}
    assert requests[0].headers["x-request-id"] == str(attempt)


@pytest.mark.requirement("BOOK-012")
async def test_an_answer_without_a_title_and_an_isbn_is_not_recognised() -> None:
    empty = {
        "title": " ",
        "author": "Ada Quill",
        "translator": None,
        "isbn": "0-306-40615-3",
        "language": None,
        "model_id": "m",
    }

    found = await recogniser(
        httpx.MockTransport(lambda _: httpx.Response(200, json=empty))
    ).read_text(SEARCH)

    assert found == Rejected("book_not_recognised")


@pytest.mark.requirement("BOOK-010")
@pytest.mark.parametrize(
    ("response", "reason", "level"),
    [
        (httpx.Response(503, json={"code": "recogniser_unavailable"}), "status", "warning"),
        (httpx.Response(500), "status", "warning"),
        (httpx.Response(422, json={"code": "request_malformed"}), "status", "error"),
        (httpx.Response(200, json={"title": 3}), "answer_outside_contract", "warning"),
        (httpx.Response(200, text="not json"), "answer_outside_contract", "warning"),
    ],
)
async def test_an_unusable_answer_means_the_recogniser_is_unavailable(
    response: httpx.Response, reason: str, level: str, caplog: pytest.LogCaptureFixture
) -> None:
    transport = httpx.MockTransport(lambda _: response)

    assert await recogniser(transport).read_photo(PHOTO) == Rejected("book_recognition_unavailable")
    assert await recogniser(transport).read_text(SEARCH) == Rejected("book_recognition_unavailable")

    lines = [line_of(record) for record in caplog.records if record.name == READER_LOGGER]
    assert len(lines) == 2
    assert {line["level"] for line in lines} == {level}
    if level == "warning":
        assert {line["reason"] for line in lines} == {reason}
        assert {line["event"] for line in lines} == {"recogniser_gave_no_answer"}
    else:
        assert {line["event"] for line in lines} == {"recogniser_refused_request"}


@pytest.mark.requirement("BOOK-010")
async def test_a_recogniser_that_cannot_be_reached_or_answers_late_is_unavailable(
    caplog: pytest.LogCaptureFixture,
) -> None:
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    def stall(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("no data", request=request)

    assert await recogniser(httpx.MockTransport(refuse)).read_text(SEARCH) == Rejected(
        "book_recognition_unavailable"
    )
    assert await recogniser(httpx.MockTransport(stall)).read_text(SEARCH) == Rejected(
        "book_recognition_unavailable"
    )
    reasons = [
        line_of(record)["reason"] for record in caplog.records if record.name == READER_LOGGER
    ]
    assert reasons == ["unreachable", "timeout"]


@pytest.mark.requirement("BOOK-010")
async def test_the_photo_and_the_text_have_their_own_time_limits() -> None:
    async def never(_request: httpx.Request) -> httpx.Response:
        _ = await asyncio.Event().wait()
        return httpx.Response(200, json=READ)

    hasty_photo = recogniser(httpx.MockTransport(never), photo_limit=0.001, text_limit=60)
    assert await hasty_photo.read_photo(PHOTO) == Rejected("book_recognition_unavailable")

    hasty_text = recogniser(httpx.MockTransport(never), photo_limit=60, text_limit=0.001)
    assert await hasty_text.read_text(SEARCH) == Rejected("book_recognition_unavailable")


@pytest.mark.requirement("PRIV-005")
async def test_no_log_line_holds_the_photo_the_text_or_the_answer(
    caplog: pytest.LogCaptureFixture,
) -> None:
    answers = [
        httpx.Response(503, json={"code": "recogniser_unavailable"}),
        httpx.Response(422, json={"code": "request_malformed"}),
        httpx.Response(200, json={"title": READ["title"], "author": 3}),
        httpx.Response(200, json=READ | {"title": None, "isbn": None}),
    ]
    for answer in answers:
        transport = httpx.MockTransport(lambda _, answer=answer: answer)
        _ = await recogniser(transport).read_photo(PHOTO)
        _ = await recogniser(transport).read_text(SEARCH)

    written = "".join(JsonLines().format(record) for record in caplog.records)
    assert written
    for secret in (
        base64.b64encode(PHOTO.content).decode(),
        PHOTO.content.decode("latin-1"),
        str(SEARCH),
        READ["title"],
        READ["author"],
    ):
        assert secret not in written
