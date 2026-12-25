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
QUESTIONS = (
    ("What is this passage about?", ("What it tells", "A spaceship", "A recipe")),
    ("Who is in this passage?", ("Those in the text", "Nobody at all", "A robot")),
    ("Where can you find the answer?", ("In the pages", "In the sky", "In a shoe")),
)


def fixed_check(request: AssessmentRequest) -> Check:
    """Three things left out and a question on each, the right option first."""
    quote = " ".join(request.passage[0].split()[:QUOTED_WORDS])
    return Check(
        misunderstandings=(),
        missing=tuple(Missing(what=question, passage_quote=quote) for question, _ in QUESTIONS),
        questions=tuple(
            Question(question=question, options=options, answer=0, passage_quote=quote)
            for question, options in QUESTIONS
        ),
    )


@dataclass(frozen=True, slots=True)
class FixedProvider(LlmProvider):
    @override
    async def check(
        self, request: AssessmentRequest, instructions: str, material: str
    ) -> CheckWritten | ProviderUnavailable:
        return CheckWritten(check=fixed_check(request), model_id="fixed")
