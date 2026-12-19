import pytest
from pydantic import ValidationError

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
