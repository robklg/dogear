"""The assessment worker at its boundary: the worker contract over HTTP.

The LLM provider is the fixed provider; everything else is the worker as it
runs.
"""

import json
import logging
from dataclasses import dataclass
from typing import override
from uuid import UUID

import httpx
import pytest
from pydantic import ValidationError

from dogear_logs.lines import JsonLines, line_of
from dogear_worker.app import build_app
from dogear_worker.ports import CheckWritten, LlmProvider, ProviderUnavailable, Recogniser
from dogear_worker.providers.fixed import FixedProvider
from dogear_worker.providers.fixed_recogniser import FixedRecogniser
from dogear_worker.rubrics import VERSION
from dogear_worker_contract.assessment import (
    ASSESSMENT_PATH,
    SUMMARY_MAX_LENGTH,
    AssessmentRequest,
    AssessmentResponse,
)

SUMMARY = "A fox outwits a crow."
JSON = {"content-type": "application/json"}
REQUEST = AssessmentRequest(
    language="en",
    passage=["The fox sat by the river."],
    earlier=[],
    absent_before=False,
    summary=SUMMARY,
    own_language="nl",
    youngest=9,
    oldest=11,
    basic_questions=3,
    inferential_questions=2,
)


def body(**change: object) -> str:
    return json.dumps(REQUEST.model_dump(mode="json") | change)


OUTSIDE_THE_CONTRACT = (
    "{}",
    body(summary=""),
    body(summary="a" * (SUMMARY_MAX_LENGTH + 1)),
    body(summary=5),
    "not json",
)


def worker(provider: LlmProvider, recogniser: Recogniser | None = None) -> httpx.AsyncClient:
    transport = httpx.ASGITransport(app=build_app(provider, recogniser or FixedRecogniser()))
    return httpx.AsyncClient(transport=transport, base_url="http://worker.test")


async def ask(provider: LlmProvider, content: str) -> httpx.Response:
    async with worker(provider) as client:
        return await client.post(ASSESSMENT_PATH, content=content, headers=JSON)


@dataclass(frozen=True)
class UnavailableProvider(LlmProvider):
    @override
    async def check(
        self, request: AssessmentRequest, instructions: str, material: str
    ) -> CheckWritten | ProviderUnavailable:
        return ProviderUnavailable()


@pytest.mark.requirement("ASM-005")
async def test_a_request_of_the_contract_gets_a_response_of_the_contract() -> None:
    response = await ask(FixedProvider(), body())

    assert response.status_code == httpx.codes.OK
    answer = AssessmentResponse.model_validate_json(response.content)
    assert (answer.model_id, answer.rubric_version) == ("fixed", VERSION)


async def test_the_longest_summary_of_the_contract_is_assessed() -> None:
    response = await ask(FixedProvider(), body(summary="a" * SUMMARY_MAX_LENGTH))

    assert response.status_code == httpx.codes.OK


@pytest.mark.parametrize("content", OUTSIDE_THE_CONTRACT)
async def test_a_request_outside_the_contract_is_refused(content: str) -> None:
    response = await ask(FixedProvider(), content)

    assert response.status_code == httpx.codes.UNPROCESSABLE_ENTITY


@pytest.mark.requirement("PRIV-002")
async def test_a_request_that_names_a_reader_is_refused() -> None:
    response = await ask(FixedProvider(), body(reader="Bookworm"))

    assert response.status_code == httpx.codes.UNPROCESSABLE_ENTITY


@pytest.mark.requirement("ASM-006")
async def test_an_unavailable_llm_provider_makes_the_worker_unavailable() -> None:
    response = await ask(UnavailableProvider(), body())

    assert response.status_code == httpx.codes.SERVICE_UNAVAILABLE
    with pytest.raises(ValidationError):
        _ = AssessmentResponse.model_validate_json(response.content)


@pytest.mark.requirement("ASM-011")
@pytest.mark.parametrize("content", OUTSIDE_THE_CONTRACT)
async def test_a_request_outside_the_contract_is_answered_with_a_code(content: str) -> None:
    response = await ask(FixedProvider(), content)

    assert response.status_code == httpx.codes.UNPROCESSABLE_ENTITY
    assert response.json() == {"code": "request_malformed"}


@pytest.mark.requirement("ASM-011")
async def test_a_path_that_the_worker_does_not_serve_is_answered_with_a_code() -> None:
    async with worker(FixedProvider()) as client:
        response = await client.post("/no-such-path", content="{}", headers=JSON)

    assert response.status_code == httpx.codes.NOT_FOUND
    assert response.json() == {"code": "path_unknown"}


@pytest.mark.requirement("ASM-011")
async def test_a_method_that_the_worker_does_not_serve_is_answered_with_a_code() -> None:
    async with worker(FixedProvider()) as client:
        response = await client.get(ASSESSMENT_PATH)

    assert response.status_code == httpx.codes.METHOD_NOT_ALLOWED
    assert response.json() == {"code": "method_unsupported"}
    assert response.headers["allow"] == "POST"


@pytest.mark.requirement("ASM-011")
async def test_an_unavailable_llm_provider_is_answered_with_a_code() -> None:
    response = await ask(UnavailableProvider(), body())

    assert response.status_code == httpx.codes.SERVICE_UNAVAILABLE
    assert response.json() == {"code": "llm_provider_unavailable"}


class FaultyProvider(LlmProvider):
    """Raises as a library does: with a message that quotes what it failed on."""

    @override
    async def check(
        self, request: AssessmentRequest, instructions: str, material: str
    ) -> CheckWritten | ProviderUnavailable:
        raise RuntimeError(f"no check of {material}")


@pytest.mark.requirement("LOG-001")
@pytest.mark.requirement("PRIV-003")
async def test_a_fault_is_answered_with_a_code_and_leaves_a_line_without_the_summary(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.INFO):
        response = await ask(FaultyProvider(), body())

    assert response.status_code == httpx.codes.INTERNAL_SERVER_ERROR
    assert response.json() == {"code": "internal_error"}
    (record,) = [record for record in caplog.records if record.name == "dogear_logs.requests"]
    line = line_of(record)
    assert line["event"] == "request_failed"
    assert line["route"] == ASSESSMENT_PATH
    assert line["request_id"] == UUID(response.headers["x-request-id"])
    assert SUMMARY not in JsonLines().format(record)


@pytest.mark.requirement("LOG-002")
async def test_the_worker_answers_and_logs_with_the_id_that_the_core_server_sent(
    caplog: pytest.LogCaptureFixture,
) -> None:
    attempt = UUID(int=401)

    with caplog.at_level(logging.INFO):
        async with worker(FixedProvider()) as client:
            response = await client.post(
                ASSESSMENT_PATH, content=body(), headers={**JSON, "x-request-id": str(attempt)}
            )

    (record,) = [record for record in caplog.records if record.name == "dogear_logs.requests"]
    assert line_of(record)["request_id"] == attempt
    assert response.headers["x-request-id"] == str(attempt)
