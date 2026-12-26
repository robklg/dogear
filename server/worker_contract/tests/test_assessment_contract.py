import json

import pytest
from pydantic import ValidationError

from dogear_worker_contract.assessment import (
    QUESTIONS_MAX,
    SUMMARY_MAX_LENGTH,
    AskedQuestion,
    AssessmentRequest,
    AssessmentResponse,
    Missing,
    Misunderstanding,
)
from dogear_worker_contract.problem import Problem

REQUEST = AssessmentRequest(
    language="en",
    passage=["The fox sat by the river."],
    earlier=[],
    absent_before=False,
    summary="A fox sits.",
    own_language="nl",
    youngest=9,
    oldest=11,
    basic_questions=3,
    inferential_questions=2,
)
QUESTION = AskedQuestion(
    question="Who sat?", options=["a fox", "a crow", "a hen"], answer=0, passage_quote="The fox sat"
)
RESPONSE = AssessmentResponse(
    misunderstandings=[
        Misunderstanding(explanation="No crow.", summary_quote="A crow", passage_quote="")
    ],
    missing=[Missing(what="The river.", passage_quote="by the river")],
    basic_questions=[QUESTION],
    inferential_questions=[QUESTION],
    model_id="model-a",
    rubric_version="assessment-2",
)


@pytest.mark.requirement("PRIV-002")
def test_a_request_carries_nothing_about_the_reader_but_the_ages_of_their_tier() -> None:
    assert set(AssessmentRequest.model_fields) == {
        "language",
        "passage",
        "earlier",
        "absent_before",
        "summary",
        "own_language",
        "youngest",
        "oldest",
        "basic_questions",
        "inferential_questions",
    }


@pytest.mark.parametrize("kind", ["basic_questions", "inferential_questions"])
@pytest.mark.parametrize("number", [-1, QUESTIONS_MAX + 1])
def test_a_number_of_questions_outside_the_bounds_is_refused(kind: str, number: int) -> None:
    body = json.dumps(REQUEST.model_dump(mode="json") | {kind: number})

    with pytest.raises(ValidationError):
        _ = AssessmentRequest.model_validate_json(body)


@pytest.mark.parametrize("request_", [REQUEST, REQUEST.model_copy(update={"summary": None})])
def test_a_request_survives_the_wire(request_: AssessmentRequest) -> None:
    received = AssessmentRequest.model_validate_json(request_.model_dump_json())

    assert received == request_


def test_a_response_survives_the_wire() -> None:
    received = AssessmentResponse.model_validate_json(RESPONSE.model_dump_json())

    assert received == RESPONSE


@pytest.mark.requirement("PRIV-002")
def test_a_request_with_an_unknown_field_is_refused() -> None:
    body = json.dumps(REQUEST.model_dump(mode="json") | {"reader": "r"})

    with pytest.raises(ValidationError, match="extra_forbidden"):
        _ = AssessmentRequest.model_validate_json(body)


@pytest.mark.parametrize(
    "change",
    [
        {"summary": ""},
        {"summary": "a" * (SUMMARY_MAX_LENGTH + 1)},
        {"own_language": "dutch"},
        {"youngest": -1},
        {"passage": []},
    ],
)
def test_a_request_outside_the_bounds_is_refused(change: dict[str, object]) -> None:
    body = json.dumps(REQUEST.model_dump(mode="json") | change)

    with pytest.raises(ValidationError):
        _ = AssessmentRequest.model_validate_json(body)


def test_a_refused_message_keeps_its_content_out_of_the_error() -> None:
    body = json.dumps(REQUEST.model_dump(mode="json") | {"summary": "fox " * SUMMARY_MAX_LENGTH})

    with pytest.raises(ValidationError) as refused:
        _ = AssessmentRequest.model_validate_json(body)

    assert "fox " not in str(refused.value)


@pytest.mark.parametrize(
    "change",
    [
        {"options": ["a fox", "a crow"]},
        {"options": ["a fox", "a crow", ""]},
        {"answer": 3},
        {"answer": -1},
        {"question": ""},
    ],
)
@pytest.mark.parametrize("kind", ["basic_questions", "inferential_questions"])
def test_a_question_that_breaks_the_contract_is_refused(
    change: dict[str, object], kind: str
) -> None:
    body = RESPONSE.model_dump(mode="json")
    body[kind] = [QUESTION.model_dump(mode="json") | change]

    with pytest.raises(ValidationError):
        _ = AssessmentResponse.model_validate_json(json.dumps(body))


@pytest.mark.parametrize(
    "change",
    [
        {"model_id": ""},
        {"rubric_version": ""},
        {"basic_questions": [QUESTION.model_dump()] * (QUESTIONS_MAX + 1)},
        {"inferential_questions": [QUESTION.model_dump()] * (QUESTIONS_MAX + 1)},
    ],
)
def test_a_response_that_breaks_the_contract_is_refused(change: dict[str, object]) -> None:
    body = json.dumps(RESPONSE.model_dump(mode="json") | change)

    with pytest.raises(ValidationError):
        _ = AssessmentResponse.model_validate_json(body)


@pytest.mark.requirement("ASM-011")
def test_a_problem_survives_the_wire() -> None:
    problem = Problem(code="request_malformed")

    assert Problem.model_validate_json(problem.model_dump_json()) == problem
    assert set(Problem.model_fields) == {"code"}


@pytest.mark.requirement("ASM-011")
def test_a_problem_names_a_code_of_the_closed_set() -> None:
    with pytest.raises(ValidationError):
        _ = Problem.model_validate_json('{"code": "no such code"}')
