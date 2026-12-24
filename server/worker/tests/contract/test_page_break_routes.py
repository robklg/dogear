"""The page breaks of the worker at its boundary: the worker contract over HTTP."""

import httpx
import pytest

from dogear_worker.app import (
    PAGE_BREAK_MODEL_VARIABLE,
    PAGE_READER_VARIABLE,
    ConfigurationError,
    build_app,
    page_break_checker_from,
)
from dogear_worker.ports import PageBreakChecker
from dogear_worker.providers.anthropic_page_break_checker import AnthropicPageBreakChecker
from dogear_worker.providers.fixed import FixedProvider
from dogear_worker.providers.fixed_page_break_checker import FixedPageBreakChecker
from dogear_worker.providers.fixed_recogniser import FixedRecogniser
from dogear_worker.providers.no_page_break_checker import NoPageBreakChecker
from dogear_worker_contract.page_break import PAGE_BREAK_PATH, PageBreakRequest, PageBreakResponse

BODY = PageBreakRequest(language="en", first="An owl", second="woke.").model_dump_json()


async def post(checker: PageBreakChecker, body: str) -> httpx.Response:
    app = build_app(FixedProvider(), FixedRecogniser(), page_break_checker=checker)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://worker.test") as client:
        return await client.post(
            PAGE_BREAK_PATH, content=body, headers={"content-type": "application/json"}
        )


@pytest.mark.requirement("SCAN-040")
async def test_the_fixed_checker_finds_every_page_break_unclear() -> None:
    response = await post(FixedPageBreakChecker(), BODY)

    assert response.status_code == httpx.codes.OK
    answer = PageBreakResponse.model_validate_json(response.content)
    assert (answer.answer, answer.model_id) == ("unclear", "fixed")


async def test_no_checker_is_unavailable() -> None:
    response = await post(NoPageBreakChecker(), BODY)

    assert (response.status_code, response.json()) == (
        503,
        {"code": "page_break_checker_unavailable"},
    )


@pytest.mark.requirement("PRIV-002")
async def test_a_request_that_names_a_reader_is_refused() -> None:
    response = await post(FixedPageBreakChecker(), BODY[:-1] + ',"reader":"someone"}')

    assert (response.status_code, response.json()) == (422, {"code": "request_malformed"})


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("fixed", FixedPageBreakChecker),
        ("none", NoPageBreakChecker),
        ("anthropic", AnthropicPageBreakChecker),
    ],
)
def test_the_page_reader_setting_chooses_the_checker(name: str, expected: type) -> None:
    checker = page_break_checker_from({PAGE_READER_VARIABLE: name, "ANTHROPIC_API_KEY": "key"})

    assert type(checker) is expected


def test_another_model_can_check() -> None:
    checker = page_break_checker_from(
        {
            PAGE_READER_VARIABLE: "anthropic",
            "ANTHROPIC_API_KEY": "key",
            PAGE_BREAK_MODEL_VARIABLE: "another-model",
        }
    )

    assert isinstance(checker, AnthropicPageBreakChecker)
    assert checker.model == "another-model"


@pytest.mark.parametrize("environment", [{}, {PAGE_READER_VARIABLE: "anthropic"}])
def test_an_unknown_name_or_a_missing_key_refuses_to_start(environment: dict[str, str]) -> None:
    with pytest.raises(ConfigurationError):
        _ = page_break_checker_from(environment)
