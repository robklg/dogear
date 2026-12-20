import json

import httpx
import pytest

from dogear_adapters.worker_client import HttpSummaryAssessor
from dogear_application.ports import Judgement
from dogear_domain import reading
from dogear_domain.reading import SummaryText
from dogear_domain.rejection import Rejected
from dogear_logs.lines import JsonLines, line_of
from dogear_worker_contract import summary_assessment

LOGGER = "dogear_adapters.worker_client"
TEXT = SummaryText("A fox outwits a crow.")
ANSWER = {"score": 70, "model_id": "model-a", "rubric_version": "summary-1"}


def assessor(handler: httpx.MockTransport) -> HttpSummaryAssessor:
    return HttpSummaryAssessor(httpx.AsyncClient(transport=handler, base_url="http://worker"))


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


@pytest.mark.requirement("ASM-003")
@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(503),
        httpx.Response(200, json={"score": 700, "model_id": "m", "rubric_version": "r"}),
        httpx.Response(200, text="not json"),
    ],
)
async def test_an_unusable_answer_means_the_worker_is_unavailable(
    response: httpx.Response, caplog: pytest.LogCaptureFixture
) -> None:
    judgement = await assessor(httpx.MockTransport(lambda _: response)).assess(TEXT)

    assert judgement == Rejected("assessor_unavailable")
    (record,) = [record for record in caplog.records if record.name == LOGGER]
    assert line_of(record)["event"] == "assessment_worker_gave_no_answer"
    assert line_of(record)["level"] == "warning"
    assert TEXT not in JsonLines().format(record)


@pytest.mark.requirement("ASM-003")
async def test_a_worker_that_cannot_be_reached_is_unavailable() -> None:
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    judgement = await assessor(httpx.MockTransport(refuse)).assess(TEXT)

    assert judgement == Rejected("assessor_unavailable")


def test_the_worker_accepts_every_summary_that_the_domain_accepts() -> None:
    assert reading.SUMMARY_MAX_LENGTH <= summary_assessment.SUMMARY_MAX_LENGTH
