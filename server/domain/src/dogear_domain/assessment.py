"""Assessments: judgements of a summary, with the model and rubric that produced them."""

from dataclasses import dataclass
from datetime import datetime
from typing import Literal, NewType

from dogear_domain.identifiers import AssessmentId, SummaryId
from dogear_domain.rejection import Rejected

SCORE_MAX = 100

Score = NewType("Score", int)
ModelId = NewType("ModelId", str)
RubricVersion = NewType("RubricVersion", str)
type OriginRejection = Literal["assessment_model_missing", "assessment_rubric_missing"]
type ScoreRejection = Literal["assessment_score_out_of_range"]


@dataclass(frozen=True, slots=True)
class Origin:
    """What produced an assessment. Scores are comparable within one origin."""

    model: ModelId
    rubric: RubricVersion


@dataclass(frozen=True, slots=True)
class Assessment:
    id: AssessmentId
    summary: SummaryId
    score: Score
    origin: Origin
    assessed_at: datetime


def parse_origin(model: str, rubric: str) -> Origin | Rejected[OriginRejection]:
    if not model.strip():
        return Rejected("assessment_model_missing")
    if not rubric.strip():
        return Rejected("assessment_rubric_missing")
    return Origin(model=ModelId(model.strip()), rubric=RubricVersion(rubric.strip()))


def record_assessment(
    assessment_id: AssessmentId, summary: SummaryId, score: int, origin: Origin, now: datetime
) -> Assessment | Rejected[ScoreRejection]:
    if not 0 <= score <= SCORE_MAX:
        return Rejected("assessment_score_out_of_range")
    return Assessment(
        id=assessment_id, summary=summary, score=Score(score), origin=origin, assessed_at=now
    )
