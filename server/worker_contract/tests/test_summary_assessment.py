import pytest
from pydantic import ValidationError

from dogear_worker_contract.problem import Problem
from dogear_worker_contract.summary_assessment import (
    SUMMARY_MAX_LENGTH,
    SummaryAssessmentRequest,
    SummaryAssessmentResponse,
)

RESPONSE = SummaryAssessmentResponse(score=70, model_id="model-a", rubric_version="summary-1")


@pytest.mark.requirement("PRIV-002")
def test_a_request_carries_the_summary_and_nothing_about_the_reader() -> None:
    assert set(SummaryAssessmentRequest.model_fields) == {"summary"}


def test_a_request_survives_the_wire() -> None:
    request = SummaryAssessmentRequest(summary="A fox outwits a crow.")

    received = SummaryAssessmentRequest.model_validate_json(request.model_dump_json())

    assert received == request


def test_a_response_survives_the_wire() -> None:
    received = SummaryAssessmentResponse.model_validate_json(RESPONSE.model_dump_json())

    assert received == RESPONSE


@pytest.mark.requirement("PRIV-002")
def test_a_request_with_an_unknown_field_is_refused() -> None:
    with pytest.raises(ValidationError, match="extra_forbidden"):
        _ = SummaryAssessmentRequest.model_validate_json('{"summary": "A fox.", "reader": "r"}')


@pytest.mark.parametrize("summary", ["", "a" * (SUMMARY_MAX_LENGTH + 1)])
def test_a_request_with_a_summary_outside_the_bounds_is_refused(summary: str) -> None:
    with pytest.raises(ValidationError):
        _ = SummaryAssessmentRequest(summary=summary)


def test_a_refused_message_keeps_its_content_out_of_the_error() -> None:
    with pytest.raises(ValidationError) as request:
        _ = SummaryAssessmentRequest(summary="fox " * SUMMARY_MAX_LENGTH)
    with pytest.raises(ValidationError) as response:
        _ = SummaryAssessmentResponse.model_validate_json(
            '{"score": 70, "model_id": "model-a", "rubric_version": 5550123}'
        )

    assert "fox" not in str(request.value)
    assert "5550123" not in str(response.value)


@pytest.mark.parametrize(
    "response",
    [
        '{"score": 101, "model_id": "model-a", "rubric_version": "summary-1"}',
        '{"score": -1, "model_id": "model-a", "rubric_version": "summary-1"}',
        '{"score": "70", "model_id": "model-a", "rubric_version": "summary-1"}',
        '{"score": 70, "model_id": "", "rubric_version": "summary-1"}',
        '{"score": 70, "model_id": "model-a", "rubric_version": ""}',
        '{"score": 70, "model_id": "model-a"}',
    ],
)
def test_a_response_that_breaks_the_contract_is_refused(response: str) -> None:
    with pytest.raises(ValidationError):
        _ = SummaryAssessmentResponse.model_validate_json(response)


@pytest.mark.requirement("ASM-011")
def test_a_problem_survives_the_wire() -> None:
    problem = Problem(code="request_malformed")

    assert Problem.model_validate_json(problem.model_dump_json()) == problem
    assert set(Problem.model_fields) == {"code"}


@pytest.mark.requirement("ASM-011")
def test_a_problem_names_a_code_of_the_closed_set() -> None:
    with pytest.raises(ValidationError):
        _ = Problem.model_validate_json('{"code": "no such code"}')
