"""The port of a model, and what a request costs.

Another provider is another adapter of this port, with its prices.
"""

import json
from dataclasses import dataclass, field
from typing import Literal, Protocol

from pydantic import BaseModel

HAIKU = "claude-haiku-5-5"
SONNET = "claude-sonnet-5-6"
OPUS = "claude-opus-5-6"
JUDGE = "claude-fable-5-2"
CANDIDATES = (HAIKU, SONNET, OPUS)
# Dollars for a million tokens of input and of output; Haiku up to 100,000 tokens of input.
PRICES: dict[str, tuple[float, float]] = {
    HAIKU: (0.10, 0.50),
    SONNET: (2.0, 10.0),
    OPUS: (4.0, 20.0),
    JUDGE: (8.0, 40.0),
}
# What the API adds to the input of a request, at most.
ADDED_TOKENS = 1000
# The most visual tokens of one image, at the high resolution of the current models.
IMAGE_TOKENS = 4784

type Effort = Literal["low", "medium", "high"]
# `timed_out`: no answer came back, and the request may be paid for.
# `rejected`: the service takes no such request, so the run ends.
type Status = Literal[
    "ok", "refused", "cut", "malformed", "other_model", "service_error", "timed_out", "rejected"
]


@dataclass(frozen=True)
class Request:
    model: str
    effort: Effort
    instructions: str
    content: str
    answer: type[BaseModel]
    max_tokens: int
    # A photo that is sent ahead of the content, and its media type.
    image: bytes | None = field(default=None, repr=False)
    media_type: str = ""

    def schema(self) -> str:
        return json.dumps(self.answer.model_json_schema(), sort_keys=True)


@dataclass(frozen=True)
class Reply:
    status: Status
    text: str = ""
    served_model: str = ""
    stop_reason: str = ""
    input_tokens: int = 0
    output_tokens: int = 0


class Model(Protocol):
    async def ask(self, request: Request) -> Reply: ...


def cost(model: str, input_tokens: int, output_tokens: int) -> float:
    input_price, output_price = PRICES[model]
    return (input_tokens * input_price + output_tokens * output_price) / 1_000_000


def highest_cost(request: Request) -> float:
    """What a request costs at most: a token holds a byte of text or more."""
    text = request.instructions + request.content + request.schema()
    image = 0 if request.image is None else IMAGE_TOKENS
    return cost(request.model, len(text.encode()) + ADDED_TOKENS + image, request.max_tokens)
