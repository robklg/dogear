from datetime import UTC, datetime
from uuid import UUID

import pytest

from dogear_domain.assessment import (
    Answer,
    ModelId,
    Origin,
    Question,
    QuestionDraft,
    RubricVersion,
    answer_question,
    parse_origin,
    quoted_question,
)
from dogear_domain.identifiers import QuestionId
from dogear_domain.reading import (
    Framing,
    Legibility,
    Page,
    PageDigest,
    PageText,
    quote_start,
    words_of,
)
from dogear_domain.rejection import Rejected

NOW = datetime(2026, 3, 14, 16, 30, tzinfo=UTC)
ORIGIN = Origin(model=ModelId("model-a"), rubric=RubricVersion("assessment-1"))
QUESTION = QuestionId(UUID(int=3))
OPTIONS = ("a boat", "a bridge", "a kite")
QUOTE = "built a bridge of old planks"


def page(number: int | None, text: str) -> Page:
    framing: Framing = "whole"
    legibility: Legibility = "clear"
    words = len(text.split())
    return Page(number, words, PageDigest(text), PageText(text), framing, legibility)


PASSAGE = [
    [page(12, "The fox sat by the river."), page(13, "Then it built a bridge of old planks.")]
]


def draft(
    *,
    text: str = "What did the fox build?",
    options: tuple[str, ...] = OPTIONS,
    right: int = 1,
    quote: str = QUOTE,
) -> QuestionDraft:
    return QuestionDraft(text=text, options=options, right=right, quote=quote)


def asked(
    given: QuestionDraft,
    parts: list[list[Page]] = PASSAGE,
    question_id: QuestionId = QUESTION,
) -> Question | None:
    """The question of a draft, with its quote looked up in the passage."""
    place = quote_start(given.quote, [words_of(part) for part in parts])
    return quoted_question(question_id, given, place)


def question(question_id: QuestionId = QUESTION, given: QuestionDraft | None = None) -> Question:
    found = asked(given or draft(), question_id=question_id)
    assert found is not None
    return found


@pytest.mark.requirement("ASM-001")
def test_an_origin_names_a_model_and_a_rubric_version() -> None:
    origin = parse_origin(" model-a ", " assessment-1 ")

    assert origin == ORIGIN


@pytest.mark.requirement("ASM-001")
@pytest.mark.parametrize("model", ["", "  "])
def test_an_origin_without_a_model_is_refused(model: str) -> None:
    origin = parse_origin(model, "assessment-1")

    assert origin == Rejected("assessment_model_missing")


@pytest.mark.requirement("ASM-001")
@pytest.mark.parametrize("rubric", ["", "  "])
def test_an_origin_without_a_rubric_version_is_refused(rubric: str) -> None:
    origin = parse_origin("model-a", rubric)

    assert origin == Rejected("assessment_rubric_missing")


@pytest.mark.requirement("QUIZ-001")
def test_a_question_gets_the_page_where_its_quote_starts() -> None:
    found = question()

    assert (found.page, found.quote, found.text) == (13, QUOTE, "What did the fox build?")


@pytest.mark.requirement("QUIZ-001")
def test_a_quote_on_a_page_without_a_number_gives_no_page() -> None:
    found = asked(draft(), [[page(None, "It built a bridge of old planks.")]])

    assert found is not None
    assert found.page is None


@pytest.mark.requirement("QUIZ-001")
@pytest.mark.parametrize(
    "unusable",
    [
        draft(quote="built a tower of new bricks"),
        draft(quote=""),
        draft(text="  "),
        draft(options=("a boat", "a bridge")),
        draft(options=("a boat", "a bridge", " A Bridge ")),
        draft(options=("a boat", "", "a kite")),
        draft(right=3),
        draft(right=-1),
    ],
)
def test_an_unusable_question_is_dropped(unusable: QuestionDraft) -> None:
    assert asked(unusable) is None


@pytest.mark.requirement("QUIZ-001")
def test_a_quote_over_absent_pages_is_not_in_the_passage() -> None:
    parts = [[page(12, "Then it built a")], [page(15, "bridge of old planks.")]]

    assert asked(draft(), parts) is None


@pytest.mark.requirement("QUIZ-001")
@pytest.mark.parametrize("number", [0, 1, 2, 3, 4, 5])
def test_the_options_change_places_and_the_right_one_follows(number: int) -> None:
    found = question(QuestionId(UUID(int=number)))

    assert sorted(found.options) == sorted(OPTIONS)
    assert found.options[found.right] == "a bridge"


@pytest.mark.requirement("QUIZ-001")
def test_the_right_option_is_not_always_at_the_same_place() -> None:
    places = {question(QuestionId(UUID(int=number))).right for number in range(3)}

    assert places == {0, 1, 2}


@pytest.mark.requirement("QUIZ-002")
def test_an_answer_is_recorded_with_its_moment() -> None:
    answer = answer_question(question(), None, 2, NOW)

    assert answer == Answer(question=QUESTION, option=2, answered_at=NOW)


@pytest.mark.requirement("QUIZ-002")
def test_a_repeated_answer_gives_the_recorded_one() -> None:
    recorded = Answer(question=QUESTION, option=2, answered_at=NOW)

    answer = answer_question(question(), recorded, 2, NOW.replace(hour=18))

    assert answer == recorded


@pytest.mark.requirement("QUIZ-002")
def test_another_option_for_an_answered_question_is_refused() -> None:
    recorded = Answer(question=QUESTION, option=2, answered_at=NOW)

    answer = answer_question(question(), recorded, 0, NOW)

    assert answer == Rejected("question_answered")


@pytest.mark.parametrize("option", [-1, 3])
def test_an_option_that_no_question_has_is_a_fault(option: int) -> None:
    with pytest.raises(ValueError, match="option"):
        _ = answer_question(question(), None, option, NOW)
