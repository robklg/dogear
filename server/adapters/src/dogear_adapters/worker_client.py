"""The assessment worker, reached over HTTP with the worker contract."""

import logging
from dataclasses import dataclass
from typing import override

import httpx
from pydantic import ValidationError

from dogear_application.ports import AssessorRejection, Judgement, SummaryAssessor
from dogear_domain.reading import SummaryText
from dogear_domain.rejection import Rejected
from dogear_worker_contract.summary_assessment import (
    SUMMARY_ASSESSMENT_PATH,
    SummaryAssessmentRequest,
    SummaryAssessmentResponse,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class HttpSummaryAssessor(SummaryAssessor):
    """The client carries the base URL of the worker and the timeout."""

    client: httpx.AsyncClient

    @override
    async def assess(self, text: SummaryText) -> Judgement | Rejected[AssessorRejection]:
        try:
            request = SummaryAssessmentRequest(summary=text)
            response = await self.client.post(
                SUMMARY_ASSESSMENT_PATH,
                content=request.model_dump_json(),
                headers={"content-type": "application/json"},
            )
            answer = SummaryAssessmentResponse.model_validate_json(
                response.raise_for_status().content
            )
        except (httpx.HTTPError, ValidationError) as error:
            # The text of the summary stays out of the log.
            logger.warning("the assessment worker gave no usable answer: %s", type(error).__name__)
            return Rejected("assessor_unavailable")
        return Judgement(score=answer.score, model=answer.model_id, rubric=answer.rubric_version)
