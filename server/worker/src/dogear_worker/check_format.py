"""The format of the answer of a model to the check of a reading session."""

from typing import ClassVar

from pydantic import BaseModel, ConfigDict

from dogear_worker_contract.assessment import AssessmentRequest


class Format(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", frozen=True)


class Misunderstanding(Format):
    explanation: str
    summary_quote: str
    passage_quote: str


class Missing(Format):
    what: str
    passage_quote: str


class Question(Format):
    question: str
    options: tuple[str, ...]
    answer: int
    passage_quote: str


class Check(Format):
    misunderstandings: tuple[Misunderstanding, ...]
    missing: tuple[Missing, ...]
    basic_questions: tuple[Question, ...]
    inferential_questions: tuple[Question, ...]


class ExplainedWord(Format):
    word: str
    explanation: str
    question: str
    options: tuple[str, ...]
    answer: int
    passage_quote: str


# The format of a request that names words. One without keeps the format of `Check`.
class CheckWithWords(Check):
    words: tuple[ExplainedWord, ...]


class GeneralWord(Format):
    word: str
    explanation: str
    question: str
    options: tuple[str, ...]
    answer: int


class CheckWithGeneralWords(CheckWithWords):
    general_words: tuple[GeneralWord, ...]


def format_of(request: AssessmentRequest) -> type[Check]:
    """The format of the answer to a request, by the words that it names."""
    if request.general_words:
        return CheckWithGeneralWords
    return CheckWithWords if request.words else Check
