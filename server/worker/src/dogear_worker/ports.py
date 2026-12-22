"""What the assessment worker needs from an LLM provider and from a recogniser."""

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


@dataclass(frozen=True, slots=True)
class Read:
    """What a model read of a book. Any part may be missing.

    The worker contract decides whether it is usable.
    """

    title: str | None
    author: str | None
    translator: str | None
    isbn: str | None
    language: str | None
    model_id: str


@runtime_checkable
class Recogniser(Protocol):
    async def read_photo(self, content: bytes, media_type: str) -> Read | ProviderUnavailable:
        """Have a model read the title, author, translator, ISBN and language off a photo."""
        ...

    async def read_text(self, text: str) -> Read | ProviderUnavailable:
        """Have a model split a search text into a title and an author, or read an ISBN."""
        ...
