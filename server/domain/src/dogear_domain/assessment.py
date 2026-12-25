"""Assessments: what the summary of a reading session got wrong or left out, and
the questions that follow, with the model and rubric that produced them.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Literal, NewType

from dogear_domain.identifiers import AssessmentId, QuestionId, ReadingSessionId
from dogear_domain.rejection import Rejected

OPTIONS = 3
# The most questions of one assessment.
MOST_QUESTIONS = 3

ModelId = NewType("ModelId", str)
RubricVersion = NewType("RubricVersion", str)
type OriginRejection = Literal["assessment_model_missing", "assessment_rubric_missing"]
type AnswerRejection = Literal["question_answered"]
type FindingKind = Literal["misunderstanding", "missing"]


@dataclass(frozen=True, slots=True)
class Origin:
    """What produced an assessment."""

    model: ModelId
    rubric: RubricVersion


@dataclass(frozen=True, slots=True)
class Finding:
    """One thing that a summary got wrong or left out, as a model wrote it.

    The quotes are empty where there is nothing to quote.
    """

    kind: FindingKind
    text: str
    summary_quote: str
    passage_quote: str


@dataclass(frozen=True, slots=True)
class QuestionDraft:
    """A question as a model answered it, before the checks."""

    text: str
    options: Sequence[str]
    # The place of the right option, counted from 0.
    right: int
    quote: str


@dataclass(frozen=True, slots=True)
class Question:
    id: QuestionId
    text: str
    options: tuple[str, ...]
    right: int
    quote: str
    # The number of the page where the quote starts, if it has one.
    page: int | None


@dataclass(frozen=True, slots=True)
class Answer:
    question: QuestionId
    option: int
    answered_at: datetime


@dataclass(frozen=True, slots=True)
class Assessment:
    id: AssessmentId
    session: ReadingSessionId
    findings: Sequence[Finding]
    questions: Sequence[Question]
    origin: Origin
    assessed_at: datetime


def parse_origin(model: str, rubric: str) -> Origin | Rejected[OriginRejection]:
    if not model.strip():
        return Rejected("assessment_model_missing")
    if not rubric.strip():
        return Rejected("assessment_rubric_missing")
    return Origin(model=ModelId(model.strip()), rubric=RubricVersion(rubric.strip()))


def _is_complete(draft: QuestionDraft) -> bool:
    """A text, three different options and one of them right."""
    different = {option.strip().casefold() for option in draft.options} - {""}
    return (
        bool(draft.text.strip())
        and len(draft.options) == len(different) == OPTIONS
        and 0 <= draft.right < OPTIONS
    )


def quoted_question(
    question_id: QuestionId, draft: QuestionDraft, place: tuple[bool, int | None]
) -> Question | None:
    """The question of a draft, or None where it cannot be asked.

    `place` is where its quote starts in the passage, as `quote_start` of the
    reading gives it: whether it is there, and on which page. The options
    change places by the ID, because a model tends to put the right one in
    the same place.
    """
    found, page = place
    if not (found and _is_complete(draft)):
        return None
    turn = question_id.int % OPTIONS
    options = tuple(option.strip() for option in draft.options)
    return Question(
        id=question_id,
        text=draft.text.strip(),
        options=options[-turn:] + options[:-turn],
        right=(draft.right + turn) % OPTIONS,
        quote=draft.quote.strip(),
        page=page,
    )


def answer_question(
    question: Question, recorded: Answer | None, option: int, now: datetime
) -> Answer | Rejected[AnswerRejection]:
    """A question is answered once. A repeat gives the recorded answer."""
    if not 0 <= option < len(question.options):
        raise ValueError(f"question {question.id} has no option {option}")
    if recorded is None:
        return Answer(question=question.id, option=option, answered_at=now)
    return recorded if recorded.option == option else Rejected("question_answered")
