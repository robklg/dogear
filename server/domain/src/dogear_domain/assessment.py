"""Assessments: what the summary of a reading session got wrong or left out, and
the questions that follow, with the model and rubric that produced them.
"""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Literal, NewType

from dogear_domain.identifiers import AssessmentId, QuestionId, ReadingSessionId, UnknownWordId
from dogear_domain.rejection import Rejected
from dogear_domain.skills import Skill

OPTIONS = 3
# The questions of one reading session. Understanding comes from the basic ones.
BASIC_QUESTIONS = 3
# Asked in addition where the reading session holds the goal comprehension.
INFERENTIAL_QUESTIONS = 2
# Fewer usable inferential questions than this make an answer unusable.
LEAST_INFERENTIAL_QUESTIONS = 1
MOST_FINDINGS_TOLD = 3

ModelId = NewType("ModelId", str)
RubricVersion = NewType("RubricVersion", str)
type OriginRejection = Literal["assessment_model_missing", "assessment_rubric_missing"]
type AnswerRejection = Literal["question_answered"]
type FindingKind = Literal["misunderstanding", "missing"]
# A basic question has its answer stated in the passage. That of an inferential
# question follows from the passage and is not stated in it. A word question asks
# what an unknown word means.
type QuestionKind = Literal["basic", "inferential", "word"]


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
    # Whether the passage quote is in the passage, and the number of the page
    # where it starts, if it has one. Only a quoted finding is told.
    quoted: bool = False
    page: int | None = None


@dataclass(frozen=True, slots=True)
class QuestionsAsked:
    basic: int
    inferential: int


@dataclass(frozen=True, slots=True)
class QuestionDraft:
    """A question as a model answered it, before the checks."""

    text: str
    options: Sequence[str]
    # The place of the right option, counted from 0.
    right: int
    quote: str
    kind: QuestionKind = "basic"
    # The unknown word that a word question asks about.
    word: UnknownWordId | None = None


@dataclass(frozen=True, slots=True)
class WordDraft:
    """What a model wrote of one unknown word, before the checks."""

    word: str
    explanation: str
    question: QuestionDraft


@dataclass(frozen=True, slots=True)
class Explanation:
    """What an unknown word means in the sentence that holds it, or in general."""

    word: UnknownWordId
    text: str
    # Empty for a general explanation: the passage does not hold the word.
    quote: str
    # The number of the page where the quote starts, if it has one.
    page: int | None
    # The word as the book prints it, where the typed word was taken as it.
    near_match: str | None = None

    @property
    def is_general(self) -> bool:
        return not self.quote


@dataclass(frozen=True, slots=True)
class Question:
    id: QuestionId
    text: str
    options: tuple[str, ...]
    right: int
    # Empty for the word question of a general explanation.
    quote: str
    # The number of the page where the quote starts, if it has one.
    page: int | None
    kind: QuestionKind = "basic"
    word: UnknownWordId | None = None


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
    # Of the unknown words of the reading session, for those that have one.
    explanations: Sequence[Explanation] = ()


def parse_origin(model: str, rubric: str) -> Origin | Rejected[OriginRejection]:
    if not model.strip():
        return Rejected("assessment_model_missing")
    if not rubric.strip():
        return Rejected("assessment_rubric_missing")
    return Origin(model=ModelId(model.strip()), rubric=RubricVersion(rubric.strip()))


def questions_asked(goals: Sequence[Skill]) -> QuestionsAsked:
    """The number of questions of each kind for a reading session with these goals."""
    inferential = INFERENTIAL_QUESTIONS if "comprehension" in goals else 0
    return QuestionsAsked(basic=BASIC_QUESTIONS, inferential=inferential)


def findings_told(assessment: Assessment) -> tuple[Finding, ...]:
    """The findings that a reader is told: quoted ones, misunderstandings first."""
    quoted = [finding for finding in assessment.findings if finding.quoted]
    quoted.sort(key=lambda finding: finding.kind != "misunderstanding")
    return tuple(quoted[:MOST_FINDINGS_TOLD])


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
    return _asked(question_id, draft, draft.quote.strip(), page)


def general_question(question_id: QuestionId, draft: QuestionDraft) -> Question | None:
    """The word question of a general explanation, or None where it cannot be asked.

    It asks about no sentence of a book, so it has no quote (QUIZ-001).
    """
    return _asked(question_id, draft, "", None) if _is_complete(draft) else None


def _asked(question_id: QuestionId, draft: QuestionDraft, quote: str, page: int | None) -> Question:
    """A complete draft as a question."""
    options, right = _turned(
        question_id, tuple(option.strip() for option in draft.options), draft.right
    )
    return Question(
        id=question_id,
        text=draft.text.strip(),
        options=options,
        right=right,
        quote=quote,
        page=page,
        kind=draft.kind,
        word=draft.word,
    )


def _turned(
    question_id: QuestionId, options: tuple[str, ...], right: int
) -> tuple[tuple[str, ...], int]:
    turn = question_id.int % OPTIONS
    return options[-turn:] + options[:-turn], (right + turn) % OPTIONS


def asked_again(question: Question, new_id: QuestionId) -> Question:
    """A stored question as a question of its own, with its options in another order.

    A question is answered once, so asking it again takes a new one.
    """
    options, right = _turned(new_id, question.options, question.right)
    return replace(question, id=new_id, options=options, right=right)


def answer_question(
    question: Question, recorded: Answer | None, option: int, now: datetime
) -> Answer | Rejected[AnswerRejection]:
    """A question is answered once. A repeat gives the recorded answer."""
    if not 0 <= option < len(question.options):
        raise ValueError(f"question {question.id} has no option {option}")
    if recorded is None:
        return Answer(question=question.id, option=option, answered_at=now)
    return recorded if recorded.option == option else Rejected("question_answered")
