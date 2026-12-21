import asyncio
import json
import logging
from datetime import timedelta

import httpx
import pytest
from pydantic import ValidationError

from dogear_adapters.worker_client import HttpSummaryAssessor
from dogear_application.ports import Judgement
from dogear_domain import reading
from dogear_domain.reading import SummaryText
from dogear_domain.rejection import Rejected
from dogear_logs import request_id
from dogear_logs.lines import JsonLines, line_of
from dogear_worker_contract import summary_assessment

LOGGER = "dogear_adapters.worker_client"
TEXT = SummaryText("A fox outwits a crow.")
ANSWER = {"score": 70, "model_id": "model-a", "rubric_version": "summary-1"}


def assessor(handler: httpx.MockTransport) -> HttpSummaryAssessor:
    client = httpx.AsyncClient(transport=handler, base_url="http://worker")
    return HttpSummaryAssessor(client, time_limit=timedelta(seconds=5))


async def test_the_worker_receives_the_summary_and_its_answer_is_returned() -> None:
    requests: list[httpx.Request] = []

    def answer(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json=ANSWER)

    judgement = await assessor(httpx.MockTransport(answer)).assess(TEXT)

    assert judgement == Judgement(score=70, model="model-a", rubric="summary-1")
    assert [(request.method, request.url.path) for request in requests] == [
        ("POST", "/summary-assessments")
    ]
    assert json.loads(requests[0].content) == {"summary": TEXT}


@pytest.mark.requirement("LOG-002")
async def test_the_worker_receives_the_id_of_the_attempt() -> None:
    requests: list[httpx.Request] = []

    def answer(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json=ANSWER)

    with request_id.fresh() as attempt:
        _ = await assessor(httpx.MockTransport(answer)).assess(TEXT)

    assert [request.headers["x-request-id"] for request in requests] == [str(attempt)]


def records(caplog: pytest.LogCaptureFixture) -> list[logging.LogRecord]:
    return [record for record in caplog.records if record.name == LOGGER]


@pytest.mark.requirement("ASM-003")
@pytest.mark.parametrize(
    ("response", "reason"),
    [
        (httpx.Response(503), "status"),
        (
            httpx.Response(200, json={"score": 700, "model_id": "m", "rubric_version": "r"}),
            "answer_outside_contract",
        ),
        (httpx.Response(200, text="not json"), "answer_outside_contract"),
    ],
)
async def test_an_unusable_answer_means_the_worker_is_unavailable(
    response: httpx.Response, reason: str, caplog: pytest.LogCaptureFixture
) -> None:
    judgement = await assessor(httpx.MockTransport(lambda _: response)).assess(TEXT)

    assert judgement == Rejected("assessor_unavailable")
    (record,) = records(caplog)
    assert line_of(record)["event"] == "assessment_worker_gave_no_answer"
    assert line_of(record)["level"] == "warning"
    assert line_of(record)["reason"] == reason
    assert TEXT not in JsonLines().format(record)


async def test_the_line_of_an_error_status_holds_the_status(
    caplog: pytest.LogCaptureFixture,
) -> None:
    _ = await assessor(httpx.MockTransport(lambda _: httpx.Response(503))).assess(TEXT)

    (record,) = records(caplog)
    assert line_of(record)["status"] == httpx.codes.SERVICE_UNAVAILABLE


@pytest.mark.requirement("ASM-003")
async def test_a_worker_that_cannot_be_reached_is_unavailable(
    caplog: pytest.LogCaptureFixture,
) -> None:
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    judgement = await assessor(httpx.MockTransport(refuse)).assess(TEXT)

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

    judgement = await assessor(httpx.MockTransport(stall)).assess(TEXT)

    assert judgement == Rejected("assessor_unavailable")
    (record,) = records(caplog)
    assert line_of(record)["reason"] == "timeout"


@pytest.mark.requirement("ASM-003")
async def test_the_whole_question_has_one_time_limit(caplog: pytest.LogCaptureFixture) -> None:
    async def never(_request: httpx.Request) -> httpx.Response:
        _ = await asyncio.Event().wait()
        return httpx.Response(200, json=ANSWER)

    client = httpx.AsyncClient(transport=httpx.MockTransport(never), base_url="http://worker")
    hasty = HttpSummaryAssessor(client, time_limit=timedelta(milliseconds=1))

    judgement = await hasty.assess(TEXT)

    assert judgement == Rejected("assessor_unavailable")
    (record,) = records(caplog)
    assert line_of(record)["reason"] == "timeout"


@pytest.mark.requirement("ASM-003")
async def test_a_request_that_the_worker_refuses_is_a_fault_and_the_assessment_waits(
    caplog: pytest.LogCaptureFixture,
) -> None:
    judgement = await assessor(httpx.MockTransport(lambda _: httpx.Response(422))).assess(TEXT)

    assert judgement == Rejected("assessor_unavailable")
    (record,) = records(caplog)
    line = line_of(record)
    assert line["event"] == "assessment_worker_refused_request"
    assert line["level"] == "error"
    assert line["status"] == httpx.codes.UNPROCESSABLE_ENTITY
    assert TEXT not in JsonLines().format(record)


async def test_a_summary_outside_the_worker_contract_is_a_fault() -> None:
    too_long = SummaryText("a" * (summary_assessment.SUMMARY_MAX_LENGTH + 1))

    with pytest.raises(ValidationError):
        _ = await assessor(httpx.MockTransport(lambda _: httpx.Response(200))).assess(too_long)


def test_the_worker_accepts_every_summary_that_the_domain_accepts() -> None:
    assert reading.SUMMARY_MAX_LENGTH <= summary_assessment.SUMMARY_MAX_LENGTH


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

    judgement = await assessor(httpx.MockTransport(lambda _: refusal)).assess(TEXT)

    assert judgement == Rejected("assessor_unavailable")
    (record,) = records(caplog)
    assert line_of(record)["event"] == event
    assert line_of(record)["problem"] == code


async def test_the_line_of_a_refusal_without_a_code_of_the_worker_holds_none(
    caplog: pytest.LogCaptureFixture,
) -> None:
    refusal = httpx.Response(502, text="Bad Gateway")

    _ = await assessor(httpx.MockTransport(lambda _: refusal)).assess(TEXT)

    (record,) = records(caplog)
    assert line_of(record)["problem"] is None
