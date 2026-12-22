"""The page reading of the worker at its boundary: the worker contract over HTTP."""

import base64

import httpx
import pytest

from dogear_worker.app import PAGE_READER_VARIABLE, ConfigurationError, build_app, page_reader_from
from dogear_worker.ports import PageReader
from dogear_worker.providers.fixed import FixedProvider
from dogear_worker.providers.fixed_page_reader import FixedPageReader
from dogear_worker.providers.fixed_recogniser import FixedRecogniser
from dogear_worker.providers.no_page_reader import NoPageReader
from dogear_worker_contract.page_reading import (
    PAGE_READING_PATH,
    PageReadingRequest,
    PageReadingResponse,
)

JSON = {"content-type": "application/json"}
REQUEST = PageReadingRequest(
    photo=base64.b64encode(b"\xff\xd8\xff-photo").decode(),
    media_type="image/jpeg",
    language="en",
)


async def post(reader: PageReader, body: str) -> httpx.Response:
    app = build_app(FixedProvider(), FixedRecogniser(), reader)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://worker.test") as client:
        return await client.post(PAGE_READING_PATH, content=body, headers=JSON)


async def test_the_fixed_page_reader_answers_with_an_invented_page() -> None:
    response = await post(FixedPageReader(), REQUEST.model_dump_json())

    assert response.status_code == httpx.codes.OK
    answer = PageReadingResponse.model_validate_json(response.content)
    assert [page.number for page in answer.pages] == [1]
    assert answer.model_id == "fixed"


async def test_no_page_reader_is_unavailable() -> None:
    response = await post(NoPageReader(), REQUEST.model_dump_json())

    assert (response.status_code, response.json()) == (503, {"code": "page_reader_unavailable"})


@pytest.mark.requirement("PRIV-002")
async def test_a_request_that_names_a_reader_is_refused() -> None:
    body = REQUEST.model_dump_json()[:-1] + ',"reader":"someone"}'

    response = await post(FixedPageReader(), body)

    assert (response.status_code, response.json()) == (422, {"code": "request_malformed"})


async def test_a_photo_that_is_not_base64_is_refused() -> None:
    body = REQUEST.model_copy(update={"photo": "no base64!"}).model_dump_json()

    response = await post(FixedPageReader(), body)

    assert (response.status_code, response.json()) == (422, {"code": "request_malformed"})


@pytest.mark.requirement("SCAN-007")
@pytest.mark.parametrize(
    "environment", [{}, {PAGE_READER_VARIABLE: ""}, {PAGE_READER_VARIABLE: "unheard-of"}]
)
def test_a_worker_without_a_known_page_reader_does_not_start(environment: dict[str, str]) -> None:
    with pytest.raises(ConfigurationError):
        _ = page_reader_from(environment)


@pytest.mark.requirement("SCAN-007")
def test_the_page_reader_is_chosen_by_its_name() -> None:
    assert isinstance(page_reader_from({PAGE_READER_VARIABLE: "fixed"}), FixedPageReader)
    assert isinstance(page_reader_from({PAGE_READER_VARIABLE: "none"}), NoPageReader)
