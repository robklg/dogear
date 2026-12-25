"""What every message of the worker contract is."""

from typing import ClassVar

from pydantic import BaseModel, ConfigDict


class Message(BaseModel):
    """A message is immutable, and a field outside the contract is an error.

    The error of a refused message holds none of its content, so no summary reaches a log.
    """

    model_config: ClassVar[ConfigDict] = ConfigDict(
        extra="forbid", frozen=True, strict=True, hide_input_in_errors=True
    )
