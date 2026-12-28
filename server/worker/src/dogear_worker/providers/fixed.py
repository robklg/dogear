"""An LLM provider that calls no model.

It serves local runs and tests of the whole app, where the answer of a real
model would cost money and differ from run to run.
"""

import re
from dataclasses import dataclass
from typing import override

from dogear_worker.check_format import (
    Check,
    CheckWithGeneralWords,
    CheckWithWords,
    ExplainedWord,
    GeneralWord,
    Missing,
    Question,
)
from dogear_worker.ports import CheckWritten, LlmProvider, ProviderUnavailable
from dogear_worker.rubrics import VERSION
from dogear_worker_contract.assessment import AssessmentRequest
from dogear_worker_contract.raw_answer import RawAnswer

# The words of the passage that each question quotes, so the core server accepts them.
QUOTED_WORDS = 4
BASIC = (
    ("What is this passage about?", ("What it tells", "A spaceship", "A recipe")),
    ("Who is in this passage?", ("Those in the text", "Nobody at all", "A robot")),
    ("Where can you find the answer?", ("In the pages", "In the sky", "In a shoe")),
)
INFERENTIAL = (
    (
        "Why does somebody do something here?",
        ("For a reason in the text", "For no reason", "Because a robot says so"),
    ),
    ("How does somebody feel here?", ("As the text shows", "Like a stone", "Like a spaceship")),
)
LEFT_OUT = "What happens at the start of this passage."


def questions_of(
    asked: tuple[tuple[str, tuple[str, ...]], ...], number: int, quote: str
) -> tuple[Question, ...]:
    return tuple(
        Question(question=question, options=options, answer=0, passage_quote=quote)
        for question, options in asked[:number]
    )


def sentence_with(passage: list[str], word: str) -> str:
    """The sentence of the passage that holds the word."""
    sentences = (each for part in passage for each in re.split(r"(?<=[.!?])\s+", part))
    return next((each for each in sentences if word.casefold() in each.casefold()), "")


def fixed_words(request: AssessmentRequest) -> tuple[ExplainedWord, ...]:
    return tuple(
        ExplainedWord(
            word=word,
            explanation=f"What {word} means.",
            question=f"What does {word} mean here?",
            options=("What it means", "A spaceship", "A recipe"),
            answer=0,
            passage_quote=sentence_with(request.passage, word),
        )
        for word in request.words
    )


def fixed_general_words(request: AssessmentRequest) -> tuple[GeneralWord, ...]:
    return tuple(
        GeneralWord(
            word=word,
            explanation=f"What {word} usually means.",
            question=f"What does {word} mean?",
            options=("What it means", "A spaceship", "A recipe"),
            answer=0,
        )
        for word in request.general_words
    )


def fixed_answer(request: AssessmentRequest) -> Check:
    """The check in the format of the request."""
    check = fixed_check(request)
    if not (request.words or request.general_words):
        return check
    with_words = CheckWithWords(
        misunderstandings=check.misunderstandings,
        missing=check.missing,
        basic_questions=check.basic_questions,
        inferential_questions=check.inferential_questions,
        words=fixed_words(request),
    )
    if not request.general_words:
        return with_words
    return CheckWithGeneralWords(
        misunderstandings=with_words.misunderstandings,
        missing=with_words.missing,
        basic_questions=with_words.basic_questions,
        inferential_questions=with_words.inferential_questions,
        words=with_words.words,
        general_words=fixed_general_words(request),
    )


def fixed_check(request: AssessmentRequest) -> Check:
    """The questions that are asked, the right option first, and one thing left out."""
    quote = " ".join(request.passage[0].split()[:QUOTED_WORDS])
    missing = (Missing(what=LEFT_OUT, passage_quote=quote),)
    return Check(
        misunderstandings=(),
        missing=() if request.summary is None else missing,
        basic_questions=questions_of(BASIC, request.basic_questions, quote),
        inferential_questions=questions_of(INFERENTIAL, request.inferential_questions, quote),
    )


@dataclass(frozen=True, slots=True)
class FixedProvider(LlmProvider):
    @override
    async def check(
        self, request: AssessmentRequest, instructions: str, material: str
    ) -> CheckWritten | ProviderUnavailable:
        check = fixed_answer(request)
        raw = RawAnswer(
            text=check.model_dump_json(),
            stop_reason="end_turn",
            model_id="fixed",
            instructions_version=VERSION,
        )
        return CheckWritten(check=check, model_id="fixed", raw=raw)
