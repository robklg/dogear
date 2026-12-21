"""The composition root of the assessment worker, and its endpoint."""

import os
from collections.abc import Mapping
from dataclasses import dataclass

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from dogear_logs.requests import RequestLog
from dogear_worker.ports import LlmProvider, ProviderUnavailable
from dogear_worker.providers.fixed import FixedProvider
from dogear_worker.rubrics import SUMMARY_RUBRIC
from dogear_worker.summary_assessment import assess_summary
from dogear_worker_contract.problem import Problem, ProblemCode
from dogear_worker_contract.summary_assessment import (
    SUMMARY_ASSESSMENT_PATH,
    SummaryAssessmentRequest,
    SummaryAssessmentResponse,
)

LLM_PROVIDER_VARIABLE = "DOGEAR_LLM_PROVIDER"
SERVICE_UNAVAILABLE = 503
NOT_FOUND = 404
METHOD_NOT_ALLOWED = 405
UNPROCESSABLE = 422


def problem(status: int, code: ProblemCode, headers: Mapping[str, str] | None = None) -> Response:
    """A refusal: a status and a code, never text."""
    body = Problem(code=code).model_dump(mode="json")
    return JSONResponse(body, status_code=status, headers=headers)


class ConfigurationError(Exception):
    """The environment of the worker process does not say how to run it."""


@dataclass(frozen=True, slots=True)
class SummaryAssessments:
    provider: LlmProvider

    async def assess(
        self, request: SummaryAssessmentRequest
    ) -> SummaryAssessmentResponse | Response:
        answer = await assess_summary(self.provider, SUMMARY_RUBRIC, request.summary)
        if isinstance(answer, ProviderUnavailable):
            return problem(SERVICE_UNAVAILABLE, "llm_provider_unavailable")
        return answer


async def malformed_request(_request: Request, _error: Exception) -> Response:
    return problem(UNPROCESSABLE, "request_malformed")


async def refused_request(_request: Request, error: Exception) -> Response:
    """A refusal by the web framework gets a code, as the refusals of the worker do."""
    if not isinstance(error, HTTPException):
        raise error
    match error.status_code:
        case 404:
            return problem(NOT_FOUND, "path_unknown")
        case 405:
            return problem(METHOD_NOT_ALLOWED, "method_unsupported", error.headers)
        case _:
            return problem(error.status_code, "request_malformed", error.headers)


def build_app(provider: LlmProvider) -> FastAPI:
    app = FastAPI(
        openapi_url=None,
        exception_handlers={
            RequestValidationError: malformed_request,
            HTTPException: refused_request,
        },
    )
    app.add_api_route(
        SUMMARY_ASSESSMENT_PATH,
        SummaryAssessments(provider).assess,
        methods=["POST"],
        response_model=SummaryAssessmentResponse,
    )
    # Only the core server calls the worker, so the worker takes over its ID.
    app.add_middleware(RequestLog, accepts_request_id=True)
    return app


def provider_from(environment: Mapping[str, str]) -> LlmProvider:
    """A worker runs the fixed provider only where its configuration asks for it."""
    name = environment.get(LLM_PROVIDER_VARIABLE, "")
    match name:
        case "fixed":
            return FixedProvider()
        case _:
            raise ConfigurationError(
                f"{LLM_PROVIDER_VARIABLE} names no known LLM provider: {name!r}"
            )


def create_app() -> FastAPI:
    """The application that the worker process runs."""
    return build_app(provider_from(os.environ))
