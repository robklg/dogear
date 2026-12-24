"""The page break checker of the core server: the assessment worker over HTTP."""

import json
from datetime import timedelta

import httpx
import pytest

from dogear_adapters.worker_client import HttpPageBreakChecker
from dogear_application.ports import CheckedBreak, PageBreakRejection
from dogear_domain.language import Language
from dogear_domain.reading import PageText
from dogear_domain.rejection import Rejected
from dogear_logs import request_id
from dogear_logs.lines import JsonLines

FIRST = PageText("A sentence of the")
SECOND = PageText("book goes on.")
ANSWER = {"answer": "runs_on", "model_id": "m", "instructions_version": "page-break-1"}


async def check(handler: httpx.MockTransport) -> CheckedBreak | Rejected[PageBreakRejection]:
    client = httpx.AsyncClient(transport=handler, base_url="http://worker")
    checker = HttpPageBreakChecker(client, time_limit=timedelta(seconds=5))
    return await checker.check(Language("nl"), FIRST, SECOND)


@pytest.mark.requirement("PRIV-002")
async def test_the_worker_receives_two_texts_and_the_language_and_nothing_else() -> None:
    requests: list[httpx.Request] = []

    def answer(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json=ANSWER)

    with request_id.fresh() as attempt:
        checked = await check(httpx.MockTransport(answer))

    assert checked == CheckedBreak(answer="runs_on", model="m", instructions="page-break-1")
    (request,) = requests
    assert (request.method, request.url.path) == ("POST", "/page-breaks")
    assert json.loads(request.content) == {"language": "nl", "first": FIRST, "second": SECOND}
    assert request.headers["x-request-id"] == str(attempt)


@pytest.mark.requirement("PRIV-003")
@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(503, json={"code": "page_break_checker_unavailable"}),
        httpx.Response(500),
        httpx.Response(422, json={"code": "request_malformed"}),
        httpx.Response(200, json={"answer": FIRST}),
    ],
)
async def test_an_unusable_answer_means_unavailable_and_logs_no_text(
    response: httpx.Response, caplog: pytest.LogCaptureFixture
) -> None:
    checked = await check(httpx.MockTransport(lambda _: response))

    assert checked == Rejected("page_break_checker_unavailable")
    assert caplog.records
    assert all("A sentence" not in JsonLines().format(record) for record in caplog.records)


@pytest.mark.parametrize("error", [httpx.ConnectError("refused"), httpx.ReadTimeout("late")])
async def test_a_worker_that_cannot_be_reached_or_answers_late_is_unavailable(
    error: httpx.HTTPError,
) -> None:
    def fail(_: httpx.Request) -> httpx.Response:
        raise error

    assert await check(httpx.MockTransport(fail)) == Rejected("page_break_checker_unavailable")
