"""An LLM provider that calls no model.

It serves local runs and tests of the whole app, where the answer of a real
model would cost money and differ from run to run.
"""

from dataclasses import dataclass
from typing import override

from dogear_worker.ports import LlmProvider, ProviderUnavailable, Scored

FIXED_ANSWER = Scored(score=70, model_id="fixed")


@dataclass(frozen=True, slots=True)
class FixedProvider(LlmProvider):
    answer: Scored | ProviderUnavailable = FIXED_ANSWER

    @override
    async def score(self, instructions: str, text: str) -> Scored | ProviderUnavailable:
        return self.answer
