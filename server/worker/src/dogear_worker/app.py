"""The composition root of the assessment worker, and its endpoint."""

import os
from collections.abc import Mapping
from dataclasses import dataclass

from fastapi import FastAPI, HTTPException

from dogear_logs.requests import RequestLog
from dogear_worker.ports import LlmProvider, ProviderUnavailable
from dogear_worker.providers.fixed import FixedProvider
from dogear_worker.rubrics import SUMMARY_RUBRIC
from dogear_worker.summary_assessment import assess_summary
from dogear_worker_contract.summary_assessment import (
    SUMMARY_ASSESSMENT_PATH,
    SummaryAssessmentRequest,
    SummaryAssessmentResponse,
)

LLM_PROVIDER_VARIABLE = "DOGEAR_LLM_PROVIDER"
SERVICE_UNAVAILABLE = 503


class ConfigurationError(Exception):
    """The environment of the worker process does not say how to run it."""


@dataclass(frozen=True, slots=True)
class SummaryAssessments:
    provider: LlmProvider

    async def assess(self, request: SummaryAssessmentRequest) -> SummaryAssessmentResponse:
        answer = await assess_summary(self.provider, SUMMARY_RUBRIC, request.summary)
        if isinstance(answer, ProviderUnavailable):
            raise HTTPException(status_code=SERVICE_UNAVAILABLE)
        return answer


def build_app(provider: LlmProvider) -> FastAPI:
    app = FastAPI(openapi_url=None)
    app.add_api_route(
        SUMMARY_ASSESSMENT_PATH, SummaryAssessments(provider).assess, methods=["POST"]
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
