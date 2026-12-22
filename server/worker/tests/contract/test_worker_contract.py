"""The assessment worker at its boundary: the worker contract over HTTP.

The LLM provider is the fixed provider; everything else is the worker as it
runs.
"""

import json
import logging
from typing import override
from uuid import UUID

import httpx
import pytest
from pydantic import ValidationError

from dogear_logs.lines import JsonLines, line_of
from dogear_worker.app import build_app
from dogear_worker.ports import LlmProvider, ProviderUnavailable, Recogniser, Scored
from dogear_worker.providers.fixed import FixedProvider
from dogear_worker.providers.fixed_recogniser import FixedRecogniser
from dogear_worker.rubrics import SUMMARY_RUBRIC
from dogear_worker_contract.summary_assessment import (
    SUMMARY_ASSESSMENT_PATH,
    SUMMARY_MAX_LENGTH,
    SummaryAssessmentRequest,
    SummaryAssessmentResponse,
)

SUMMARY = "A fox outwits a crow."
JSON = {"content-type": "application/json"}


def worker(provider: LlmProvider, recogniser: Recogniser | None = None) -> httpx.AsyncClient:
    transport = httpx.ASGITransport(app=build_app(provider, recogniser or FixedRecogniser()))
    return httpx.AsyncClient(transport=transport, base_url="http://worker.test")


async def ask(provider: LlmProvider, body: str) -> httpx.Response:
    async with worker(provider) as client:
        return await client.post(SUMMARY_ASSESSMENT_PATH, content=body, headers=JSON)


@pytest.mark.requirement("ASM-005")
async def test_a_request_of_the_contract_gets_a_response_of_the_contract() -> None:
    provider = FixedProvider(Scored(score=70, model_id="model-a"))
    request = SummaryAssessmentRequest(summary=SUMMARY)

    response = await ask(provider, request.model_dump_json())

    assert response.status_code == httpx.codes.OK
    assert SummaryAssessmentResponse.model_validate_json(
        response.content
    ) == SummaryAssessmentResponse(
        score=70, model_id="model-a", rubric_version=SUMMARY_RUBRIC.version
    )


async def test_the_longest_summary_of_the_contract_is_assessed() -> None:
    request = SummaryAssessmentRequest(summary="a" * SUMMARY_MAX_LENGTH)

    response = await ask(FixedProvider(), request.model_dump_json())

    assert response.status_code == httpx.codes.OK


@pytest.mark.parametrize(
    "body",
    [
        json.dumps({}),
        json.dumps({"summary": ""}),
        json.dumps({"summary": "a" * (SUMMARY_MAX_LENGTH + 1)}),
        json.dumps({"summary": 5}),
        "not json",
    ],
)
async def test_a_request_outside_the_contract_is_refused(body: str) -> None:
    response = await ask(FixedProvider(), body)

    assert response.status_code == httpx.codes.UNPROCESSABLE_ENTITY


@pytest.mark.requirement("PRIV-002")
async def test_a_request_that_names_a_reader_is_refused() -> None:
    body = json.dumps({"summary": SUMMARY, "reader": "Bookworm"})

    response = await ask(FixedProvider(), body)

    assert response.status_code == httpx.codes.UNPROCESSABLE_ENTITY


@pytest.mark.requirement("ASM-006")
async def test_an_unavailable_llm_provider_makes_the_worker_unavailable() -> None:
    request = SummaryAssessmentRequest(summary=SUMMARY)

    response = await ask(FixedProvider(ProviderUnavailable()), request.model_dump_json())

    assert response.status_code == httpx.codes.SERVICE_UNAVAILABLE
    with pytest.raises(ValidationError):
        _ = SummaryAssessmentResponse.model_validate_json(response.content)


@pytest.mark.requirement("ASM-011")
@pytest.mark.parametrize(
    "body", [json.dumps({}), json.dumps({"summary": ""}), json.dumps({"summary": 5}), "not json"]
)
async def test_a_request_outside_the_contract_is_answered_with_a_code(body: str) -> None:
    response = await ask(FixedProvider(), body)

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
        response = await client.get(SUMMARY_ASSESSMENT_PATH)

    assert response.status_code == httpx.codes.METHOD_NOT_ALLOWED
    assert response.json() == {"code": "method_unsupported"}
    assert response.headers["allow"] == "POST"


@pytest.mark.requirement("ASM-011")
async def test_an_unavailable_llm_provider_is_answered_with_a_code() -> None:
    request = SummaryAssessmentRequest(summary=SUMMARY)

    response = await ask(FixedProvider(ProviderUnavailable()), request.model_dump_json())

    assert response.status_code == httpx.codes.SERVICE_UNAVAILABLE
    assert response.json() == {"code": "llm_provider_unavailable"}


class FaultyProvider(LlmProvider):
    """Raises as a library does: with a message that quotes what it failed on."""

    @override
    async def score(self, instructions: str, text: str) -> Scored | ProviderUnavailable:
        raise RuntimeError(f"no score for {text}")


@pytest.mark.requirement("LOG-001")
@pytest.mark.requirement("PRIV-003")
async def test_a_fault_is_answered_with_a_code_and_leaves_a_line_without_the_summary(
    caplog: pytest.LogCaptureFixture,
) -> None:
    request = SummaryAssessmentRequest(summary=SUMMARY)

    with caplog.at_level(logging.INFO):
        response = await ask(FaultyProvider(), request.model_dump_json())

    assert response.status_code == httpx.codes.INTERNAL_SERVER_ERROR
    assert response.json() == {"code": "internal_error"}
    (record,) = [record for record in caplog.records if record.name == "dogear_logs.requests"]
    line = line_of(record)
    assert line["event"] == "request_failed"
    assert line["route"] == SUMMARY_ASSESSMENT_PATH
    assert line["request_id"] == UUID(response.headers["x-request-id"])
    assert SUMMARY not in JsonLines().format(record)


@pytest.mark.requirement("LOG-002")
async def test_the_worker_answers_and_logs_with_the_id_that_the_core_server_sent(
    caplog: pytest.LogCaptureFixture,
) -> None:
    request = SummaryAssessmentRequest(summary=SUMMARY)
    attempt = UUID(int=401)

    with caplog.at_level(logging.INFO):
        async with worker(FixedProvider()) as client:
            response = await client.post(
                SUMMARY_ASSESSMENT_PATH,
                content=request.model_dump_json(),
                headers={**JSON, "x-request-id": str(attempt)},
            )

    (record,) = [record for record in caplog.records if record.name == "dogear_logs.requests"]
    assert line_of(record)["request_id"] == attempt
    assert response.headers["x-request-id"] == str(attempt)
