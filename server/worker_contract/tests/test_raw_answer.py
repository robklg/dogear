"""The raw answers of models that travel beside an answer or a refusal."""

import pytest
from pydantic import ValidationError

from dogear_worker_contract.assessment import ASSESSMENT_PATH, AssessmentResponse
from dogear_worker_contract.message import Message
from dogear_worker_contract.page_reading import PAGE_READING_PATH, PageReadingResponse, ReadPage
from dogear_worker_contract.problem import Problem
from dogear_worker_contract.raw_answer import (
    ASSESSMENT_RAW_PATH,
    PAGE_READING_RAW_PATH,
    RAW_ANSWER_MAX_LENGTH,
    RAW_ANSWERS_MAX,
    UNDERLINES_RAW_PATH,
    RawAnswer,
    RefusedWithRawAnswers,
    WithRawAnswers,
)
from dogear_worker_contract.underlines import UNDERLINES_PATH, UnderlinesResponse

SENTENCE = "a sentence of the book"
RAW = RawAnswer(
    text=SENTENCE, stop_reason="end_turn", model_id="model-a", instructions_version="version-1"
)
PAGES = PageReadingResponse(
    pages=[ReadPage(number=1, text=SENTENCE, framing="whole", legibility="clear")],
    model_id="model-a",
)
UNDERLINES = UnderlinesResponse(words=["owl"], model_id="model-a", instructions_version="v-1")
ASSESSMENT = AssessmentResponse(
    misunderstandings=[],
    missing=[],
    basic_questions=[],
    inferential_questions=[],
    model_id="model-a",
    rubric_version="rubric-1",
)


def raw_answer_with(**changed: str) -> RawAnswer:
    return RawAnswer.model_validate(RAW.model_dump() | changed)


@pytest.mark.requirement("KEPT-003")
def test_the_paths_with_raw_answers_follow_the_present_ones() -> None:
    present = (PAGE_READING_PATH, UNDERLINES_PATH, ASSESSMENT_PATH)
    raw = (PAGE_READING_RAW_PATH, UNDERLINES_RAW_PATH, ASSESSMENT_RAW_PATH)

    assert raw == tuple(f"{path}/with-raw-answers" for path in present)


def test_a_text_may_be_empty_and_as_long_as_its_bound() -> None:
    assert raw_answer_with(text="").text == ""
    longest = "a" * RAW_ANSWER_MAX_LENGTH
    assert raw_answer_with(text=longest).text == longest
    assert RAW_ANSWER_MAX_LENGTH == 200_000
    with pytest.raises(ValidationError):
        _ = raw_answer_with(text=longest + "a")


@pytest.mark.parametrize("name", ["stop_reason", "model_id", "instructions_version"])
def test_an_origin_is_not_empty(name: str) -> None:
    with pytest.raises(ValidationError):
        _ = raw_answer_with(**{name: ""})


def test_the_number_of_raw_answers_is_bounded() -> None:
    assert RAW_ANSWERS_MAX == 10
    _ = RefusedWithRawAnswers(
        problem=Problem(code="page_reader_unavailable"), raw_answers=[RAW] * RAW_ANSWERS_MAX
    )
    with pytest.raises(ValidationError):
        _ = RefusedWithRawAnswers(
            problem=Problem(code="page_reader_unavailable"),
            raw_answers=[RAW] * (RAW_ANSWERS_MAX + 1),
        )
    with pytest.raises(ValidationError):
        _ = WithRawAnswers[PageReadingResponse](
            answer=PAGES, raw_answers=[RAW] * (RAW_ANSWERS_MAX + 1)
        )


def survives_the_wire(message: Message) -> None:
    assert type(message).model_validate_json(message.model_dump_json()) == message


@pytest.mark.requirement("KEPT-003")
def test_an_answer_with_raw_answers_survives_the_wire() -> None:
    survives_the_wire(WithRawAnswers[PageReadingResponse](answer=PAGES, raw_answers=[RAW, RAW]))
    survives_the_wire(WithRawAnswers[UnderlinesResponse](answer=UNDERLINES, raw_answers=[RAW]))
    survives_the_wire(WithRawAnswers[AssessmentResponse](answer=ASSESSMENT, raw_answers=[]))


@pytest.mark.requirement("KEPT-003")
def test_a_refusal_with_raw_answers_survives_the_wire() -> None:
    refusal = RefusedWithRawAnswers(
        problem=Problem(code="llm_provider_unavailable"), raw_answers=[RAW]
    )

    survives_the_wire(refusal)


def test_an_unknown_field_is_refused_and_the_error_holds_no_text() -> None:
    body = RefusedWithRawAnswers(
        problem=Problem(code="llm_provider_unavailable"), raw_answers=[RAW]
    ).model_dump_json()

    with pytest.raises(ValidationError) as refused:
        _ = RefusedWithRawAnswers.model_validate_json(body[:-1] + f',"reader":"{SENTENCE}"}}')
    with pytest.raises(ValidationError) as inside:
        _ = RawAnswer.model_validate_json(RAW.model_dump_json()[:-1] + ',"reader":"someone"}')

    assert SENTENCE not in str(refused.value)
    assert SENTENCE not in str(inside.value)
