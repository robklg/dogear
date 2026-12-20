"""The request for the assessment of one summary, and the worker's response.

The request holds the text to judge and nothing about who wrote it.
"""

from typing import Annotated, ClassVar

from pydantic import BaseModel, ConfigDict, Field

SUMMARY_ASSESSMENT_PATH = "/summary-assessments"
SUMMARY_MAX_LENGTH = 4000
SCORE_MAX = 100


class Message(BaseModel):
    """A message is immutable, and a field outside the contract is an error.

    The error of a refused message holds none of its content, so no summary reaches a log.
    """

    model_config: ClassVar[ConfigDict] = ConfigDict(
        extra="forbid", frozen=True, strict=True, hide_input_in_errors=True
    )


class SummaryAssessmentRequest(Message):
    summary: Annotated[str, Field(min_length=1, max_length=SUMMARY_MAX_LENGTH)]


class SummaryAssessmentResponse(Message):
    score: Annotated[int, Field(ge=0, le=SCORE_MAX)]
    model_id: Annotated[str, Field(min_length=1)]
    rubric_version: Annotated[str, Field(min_length=1)]
