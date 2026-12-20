"""The assessment of one summary."""

from pydantic import ValidationError

from dogear_logs.events import get_logger
from dogear_worker.ports import LlmProvider, ProviderUnavailable, Scored
from dogear_worker.rubrics import Rubric
from dogear_worker_contract.summary_assessment import SummaryAssessmentResponse

logger = get_logger(__name__)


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
    except ValidationError as error:
        logger.warning("llm_provider_answer_outside_contract", cause=error)
        return ProviderUnavailable()
