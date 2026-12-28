import json

import pytest
from pydantic import ValidationError

from dogear_worker_contract.assessment import (
    ASKED_WORDS_MAX,
    ENTRY_MAX_LENGTH,
    QUESTIONS_MAX,
    SUMMARY_MAX_LENGTH,
    WORD_MAX_LENGTH,
    AskedQuestion,
    AssessmentRequest,
    AssessmentResponse,
    DictionaryEntry,
    ExplainedWord,
    GeneralWord,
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
def test_a_request_carries_nothing_about_the_reader_but_the_ages_and_the_words_they_named() -> None:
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
        "words",
        "general_words",
        "dictionary",
    }


GENERAL = GeneralWord(
    word="quondam",
    explanation="What was once so.",
    question="What does quondam mean?",
    options=["former", "a cheese", "a song"],
    answer=0,
)
ENTRY = DictionaryEntry(word="morsel", text="# A small piece.")
NEW_FIELDS = ("general_words", "dictionary")


def test_a_message_without_general_words_and_entries_holds_no_field_of_them() -> None:
    for field in NEW_FIELDS:
        assert field not in json.loads(REQUEST.model_dump_json())
    assert "general_words" not in json.loads(RESPONSE.model_dump_json())


def test_general_words_and_dictionary_entries_survive_the_wire() -> None:
    request_ = REQUEST.model_copy(update={"general_words": ["quondam"], "dictionary": [ENTRY]})
    response = RESPONSE.model_copy(update={"general_words": [GENERAL]})

    assert AssessmentRequest.model_validate_json(request_.model_dump_json()) == request_
    assert AssessmentResponse.model_validate_json(response.model_dump_json()) == response


@pytest.mark.parametrize(
    "change",
    [
        {"general_words": ["a"] * (ASKED_WORDS_MAX + 1)},
        {"general_words": [""]},
        {"general_words": ["a" * (WORD_MAX_LENGTH + 1)]},
        {"dictionary": [ENTRY.model_dump()] * (ASKED_WORDS_MAX + 1)},
        {"dictionary": [{"word": "morsel", "text": ""}]},
        {"dictionary": [{"word": "morsel", "text": "a" * (ENTRY_MAX_LENGTH + 1)}]},
        {"dictionary": [{"word": "", "text": "a"}]},
    ],
)
def test_a_request_with_general_words_or_entries_outside_the_bounds_is_refused(
    change: dict[str, object],
) -> None:
    body = json.dumps(REQUEST.model_dump(mode="json") | change)

    with pytest.raises(ValidationError):
        _ = AssessmentRequest.model_validate_json(body)


def test_an_entry_of_the_longest_text_is_taken() -> None:
    entry = DictionaryEntry(word="morsel", text="a" * ENTRY_MAX_LENGTH)

    assert len(entry.text) == ENTRY_MAX_LENGTH


@pytest.mark.parametrize(
    "change",
    [{"options": ["a", "b"]}, {"answer": 3}, {"explanation": ""}, {"passage_quote": "x"}],
)
def test_a_general_word_that_breaks_the_contract_is_refused(change: dict[str, object]) -> None:
    body = RESPONSE.model_dump(mode="json")
    body["general_words"] = [GENERAL.model_dump(mode="json") | change]

    with pytest.raises(ValidationError):
        _ = AssessmentResponse.model_validate_json(json.dumps(body))


def test_a_request_and_an_answer_without_words_hold_no_field_of_words() -> None:
    assert "words" not in json.loads(REQUEST.model_dump_json())
    assert "words" not in json.loads(RESPONSE.model_dump_json())


def test_the_words_of_a_request_and_of_an_answer_survive_the_wire() -> None:
    request_ = REQUEST.model_copy(update={"words": ["flattery"]})
    explained = ExplainedWord(
        word="flattery",
        explanation="Nice words to get something.",
        question="What is flattery?",
        options=["nice words", "a cheese", "a song"],
        answer=0,
        passage_quote="The fox sat",
    )
    response = RESPONSE.model_copy(update={"words": [explained]})

    assert AssessmentRequest.model_validate_json(request_.model_dump_json()) == request_
    assert AssessmentResponse.model_validate_json(response.model_dump_json()) == response


@pytest.mark.parametrize(
    "words", [[""], ["a" * (WORD_MAX_LENGTH + 1)], ["a"] * (ASKED_WORDS_MAX + 1)]
)
def test_words_outside_the_bounds_are_refused(words: list[str]) -> None:
    body = json.dumps(REQUEST.model_dump(mode="json") | {"words": words})

    with pytest.raises(ValidationError):
        _ = AssessmentRequest.model_validate_json(body)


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
