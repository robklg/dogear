"""The page reader of the core server: the assessment worker over HTTP."""

import base64
import json
from datetime import timedelta

import httpx
import pytest

from dogear_adapters.worker_client import HttpPageReader
from dogear_application.ports import ReadPages
from dogear_domain.language import Language
from dogear_domain.photo import Photo
from dogear_domain.reading import ReadPage
from dogear_domain.rejection import Rejected
from dogear_logs import request_id
from dogear_logs.lines import JsonLines

PHOTO = Photo(content=b"\xff\xd8\xff pages", media_type="image/jpeg")
PAGE = {"number": 3, "text": "A sentence of the book.", "framing": "partial", "legibility": "poor"}
ANSWER = {"pages": [PAGE], "model_id": "m"}


def page_reader(handler: httpx.MockTransport) -> HttpPageReader:
    client = httpx.AsyncClient(transport=handler, base_url="http://worker")
    return HttpPageReader(client, time_limit=timedelta(seconds=5))


@pytest.mark.requirement("PRIV-002")
async def test_the_worker_receives_the_photo_and_the_language_and_nothing_else() -> None:
    requests: list[httpx.Request] = []

    def answer(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json=ANSWER)

    with request_id.fresh() as attempt:
        read = await page_reader(httpx.MockTransport(answer)).read(PHOTO, Language("nl"))

    page = ReadPage(number=3, text="A sentence of the book.", framing="partial", legibility="poor")
    assert read == ReadPages(pages=[page], model="m")
    assert [(request.method, request.url.path) for request in requests] == [
        ("POST", "/page-readings")
    ]
    assert json.loads(requests[0].content) == {
        "photo": base64.b64encode(PHOTO.content).decode(),
        "media_type": "image/jpeg",
        "language": "nl",
    }
    assert requests[0].headers["x-request-id"] == str(attempt)


@pytest.mark.requirement("SCAN-001")
@pytest.mark.parametrize(
    ("given", "orientation"),
    [({"orientation": "left"}, "left"), ({}, None)],
    ids=["named", "not named"],
)
async def test_the_orientation_of_a_page_is_passed_on_and_there_is_none_without_one(
    given: dict[str, str], orientation: str | None
) -> None:
    answer = {"pages": [PAGE | given], "model_id": "m"}
    transport = httpx.MockTransport(lambda _: httpx.Response(200, json=answer))

    read = await page_reader(transport).read(PHOTO, Language("nl"))

    assert isinstance(read, ReadPages)
    assert [page.orientation for page in read.pages] == [orientation]


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(503, json={"code": "page_reader_unavailable"}),
        httpx.Response(500),
        httpx.Response(422, json={"code": "request_malformed"}),
        httpx.Response(200, json={"pages": "A sentence of the book."}),
        httpx.Response(
            200,
            json={"pages": [{"number": 3, "text": "A sentence of the book."}], "model_id": "m"},
        ),
    ],
)
@pytest.mark.requirement("PRIV-003")
async def test_an_unusable_answer_means_unavailable_and_logs_no_text(
    response: httpx.Response, caplog: pytest.LogCaptureFixture
) -> None:
    transport = httpx.MockTransport(lambda _: response)

    read = await page_reader(transport).read(PHOTO, Language("en"))

    assert read == Rejected("page_reading_unavailable")
    assert caplog.records
    assert all("A sentence" not in JsonLines().format(record) for record in caplog.records)


async def test_a_worker_that_cannot_be_reached_or_answers_late_is_unavailable() -> None:
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    def stall(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("no data", request=request)

    for handler in (refuse, stall):
        reader = page_reader(httpx.MockTransport(handler))
        assert await reader.read(PHOTO, Language("en")) == Rejected("page_reading_unavailable")
