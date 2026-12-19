"""What the assessment worker needs from an LLM provider."""

from dataclasses import dataclass
from typing import Protocol, runtime_checkable


@dataclass(frozen=True, slots=True)
class Scored:
    """A score as the model gave it. The worker contract decides whether it is usable."""

    score: int
    model_id: str


@dataclass(frozen=True, slots=True)
class ProviderUnavailable:
    """The LLM provider gave no usable answer."""


@runtime_checkable
class LlmProvider(Protocol):
    async def score(self, instructions: str, text: str) -> Scored | ProviderUnavailable:
        """Have a model score the text by the instructions."""
        ...
