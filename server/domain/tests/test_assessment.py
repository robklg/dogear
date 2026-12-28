from datetime import UTC, datetime
from uuid import UUID

import pytest

from dogear_domain.assessment import (
    Answer,
    Assessment,
    Explanation,
    Finding,
    FindingKind,
    ModelId,
    Origin,
    Question,
    QuestionDraft,
    QuestionsAsked,
    RubricVersion,
    answer_question,
    findings_told,
    general_question,
    parse_origin,
    questions_asked,
    quoted_question,
)
from dogear_domain.identifiers import AssessmentId, QuestionId, ReadingSessionId, UnknownWordId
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
from dogear_domain.skills import Skill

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


def general_draft(
    *, text: str = "What does quondam mean?", options: tuple[str, ...] = OPTIONS, right: int = 1
) -> QuestionDraft:
    return QuestionDraft(text=text, options=options, right=right, quote="", kind="word")


@pytest.mark.requirement("QUIZ-001", "WORD-017")
def test_a_general_question_has_no_quote_and_no_page() -> None:
    found = general_question(QUESTION, general_draft())

    assert found is not None
    assert (found.quote, found.page, found.kind) == ("", None, "word")


@pytest.mark.requirement("QUIZ-001", "WORD-017")
def test_a_general_question_takes_no_quote_of_its_draft() -> None:
    found = general_question(QUESTION, draft())

    assert found is not None
    assert (found.quote, found.page) == ("", None)


@pytest.mark.requirement("QUIZ-001", "WORD-017")
@pytest.mark.parametrize(
    "unusable",
    [
        general_draft(text="  "),
        general_draft(options=("a boat", "a bridge")),
        general_draft(options=("a boat", "a bridge", " A Bridge ")),
        general_draft(options=("a boat", "", "a kite")),
        general_draft(right=3),
        general_draft(right=-1),
    ],
)
def test_an_unusable_general_question_is_dropped(unusable: QuestionDraft) -> None:
    assert general_question(QUESTION, unusable) is None


@pytest.mark.requirement("QUIZ-001", "WORD-017")
@pytest.mark.parametrize("number", [0, 1, 2])
def test_the_options_of_a_general_question_change_places(number: int) -> None:
    question_id = QuestionId(UUID(int=number))

    found = general_question(question_id, general_draft())

    assert found is not None
    assert sorted(found.options) == sorted(OPTIONS)
    assert found.options[found.right] == "a bridge"
    assert found.options == question(question_id).options


@pytest.mark.requirement("WORD-017")
def test_an_explanation_without_a_quote_is_a_general_one() -> None:
    word = UnknownWordId(UUID(int=4))

    assert Explanation(word, "Once so.", "", None).is_general
    assert not Explanation(word, "Once so.", QUOTE, 13).is_general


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


@pytest.mark.requirement("QUIZ-005")
@pytest.mark.parametrize(
    ("goals", "inferential"),
    [
        ((), 0),
        (("vocabulary",), 0),
        (("comprehension",), 2),
        (("vocabulary", "comprehension", "reading_speed"), 2),
    ],
)
def test_the_goal_comprehension_adds_inferential_questions(
    goals: tuple[Skill, ...], inferential: int
) -> None:
    assert questions_asked(goals) == QuestionsAsked(basic=3, inferential=inferential)


@pytest.mark.requirement("QUIZ-007")
def test_a_question_keeps_the_kind_of_its_draft() -> None:
    drafted = QuestionDraft("Why?", OPTIONS, 1, QUOTE, kind="inferential")

    assert question(given=drafted).kind == "inferential"
    assert question().kind == "basic"


def finding(kind: FindingKind, text: str, *, quoted: bool = True) -> Finding:
    return Finding(kind, text, "", QUOTE, quoted=quoted)


def told(*findings: Finding) -> list[str]:
    assessment = Assessment(
        AssessmentId(UUID(int=1)),
        ReadingSessionId(UUID(int=2)),
        findings=findings,
        questions=(),
        origin=ORIGIN,
        assessed_at=NOW,
    )
    return [each.text for each in findings_told(assessment)]


@pytest.mark.requirement("QUIZ-006")
def test_misunderstandings_are_told_first() -> None:
    found = told(finding("missing", "a"), finding("misunderstanding", "b"))

    assert found == ["b", "a"]


@pytest.mark.requirement("QUIZ-006")
def test_at_most_three_findings_are_told() -> None:
    found = told(
        finding("missing", "a"),
        finding("missing", "b"),
        finding("misunderstanding", "c"),
        finding("missing", "d"),
        finding("misunderstanding", "e"),
    )

    assert found == ["c", "e", "a"]


@pytest.mark.requirement("QUIZ-006")
def test_a_finding_whose_quote_is_not_in_the_passage_is_not_told() -> None:
    found = told(finding("misunderstanding", "a", quoted=False), finding("missing", "b"))

    assert found == ["b"]
