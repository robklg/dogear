from datetime import UTC, datetime
from uuid import UUID

import pytest

from dogear_domain.assessment import (
    Assessment,
    ModelId,
    Origin,
    RubricVersion,
    Score,
    parse_origin,
    record_assessment,
)
from dogear_domain.identifiers import AssessmentId, SummaryId
from dogear_domain.rejection import Rejected

ASSESSMENT = AssessmentId(UUID(int=5))
SUMMARY = SummaryId(UUID(int=4))
NOW = datetime(2026, 3, 14, 16, 30, tzinfo=UTC)
ORIGIN = Origin(model=ModelId("model-a"), rubric=RubricVersion("summary-1"))


@pytest.mark.requirement("ASM-001")
def test_an_assessment_records_the_model_and_the_rubric_that_produced_it() -> None:
    assessment = record_assessment(ASSESSMENT, SUMMARY, 70, ORIGIN, now=NOW)

    assert assessment == Assessment(
        id=ASSESSMENT, summary=SUMMARY, score=Score(70), origin=ORIGIN, assessed_at=NOW
    )


@pytest.mark.requirement("ASM-001")
def test_an_origin_names_a_model_and_a_rubric_version() -> None:
    origin = parse_origin(" model-a ", " summary-1 ")

    assert origin == ORIGIN


@pytest.mark.requirement("ASM-001")
@pytest.mark.parametrize("model", ["", "  "])
def test_an_origin_without_a_model_is_refused(model: str) -> None:
    origin = parse_origin(model, "summary-1")

    assert origin == Rejected("assessment_model_missing")


@pytest.mark.requirement("ASM-001")
@pytest.mark.parametrize("rubric", ["", "  "])
def test_an_origin_without_a_rubric_version_is_refused(rubric: str) -> None:
    origin = parse_origin("model-a", rubric)

    assert origin == Rejected("assessment_rubric_missing")


@pytest.mark.parametrize("score", [0, 100])
def test_a_score_at_a_bound_is_accepted(score: int) -> None:
    assessment = record_assessment(ASSESSMENT, SUMMARY, score, ORIGIN, now=NOW)

    assert isinstance(assessment, Assessment)


@pytest.mark.parametrize("score", [-1, 101])
def test_a_score_outside_the_bounds_is_refused(score: int) -> None:
    assessment = record_assessment(ASSESSMENT, SUMMARY, score, ORIGIN, now=NOW)

    assert assessment == Rejected("assessment_score_out_of_range")
