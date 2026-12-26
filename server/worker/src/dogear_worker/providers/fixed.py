"""An LLM provider that calls no model.

It serves local runs and tests of the whole app, where the answer of a real
model would cost money and differ from run to run.
"""

from dataclasses import dataclass
from typing import override

from dogear_worker.check_format import Check, Missing, Question
from dogear_worker.ports import CheckWritten, LlmProvider, ProviderUnavailable
from dogear_worker_contract.assessment import AssessmentRequest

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
        return CheckWritten(check=fixed_check(request), model_id="fixed")
