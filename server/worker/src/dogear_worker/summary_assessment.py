"""The assessment of one summary."""

import logging

from pydantic import ValidationError

from dogear_worker.ports import LlmProvider, ProviderUnavailable, Scored
from dogear_worker.rubrics import Rubric
from dogear_worker_contract.summary_assessment import SummaryAssessmentResponse

logger = logging.getLogger(__name__)


async def assess_summary(
    provider: LlmProvider, rubric: Rubric, summary: str
) -> SummaryAssessmentResponse | ProviderUnavailable:
    answer = await provider.score(rubric.instructions, summary)
    if not isinstance(answer, Scored):
        return answer
    try:
        return SummaryAssessmentResponse(
            score=answer.score, model_id=answer.model_id, rubric_version=rubric.version
        )
    except ValidationError:
        # The text of the summary stays out of the log.
        logger.warning("the LLM provider gave an answer outside the worker contract")
        return ProviderUnavailable()
