"""The request to retell the story notes of one reading session, and the worker's response.

The request holds notes, a language and the ages of a tier, and nothing else
about who read.
"""

from typing import Annotated, Self

from pydantic import Field, model_validator

from dogear_worker_contract.assessment import AGE_MAX
from dogear_worker_contract.message import Message
from dogear_worker_contract.story_notes import StoryNotes

RETELLING_PATH = "/retellings"
RETELLING_MAX_LENGTH = 1000

type Age = Annotated[int, Field(ge=0, le=AGE_MAX)]


def is_absent(age: int | None) -> bool:
    """Whether a message leaves an age out, so it reads as before there were ages."""
    return age is None


class RetellingRequest(Message):
    # The language of the retelling. The notes are in the language of the book.
    language: Annotated[str, Field(pattern="^[a-z]{2}$")]
    notes: StoryNotes
    # The ages of the tier of the reader. The highest tier has no oldest one.
    youngest: Annotated[Age | None, Field(exclude_if=is_absent)] = None
    oldest: Annotated[Age | None, Field(exclude_if=is_absent)] = None

    @model_validator(mode="after")
    def oldest_has_youngest(self) -> Self:
        if self.oldest is not None and self.youngest is None:
            raise ValueError("oldest without youngest")
        return self


class RetellingResponse(Message):
    text: Annotated[str, Field(min_length=1, max_length=RETELLING_MAX_LENGTH)]
    model_id: Annotated[str, Field(min_length=1)]
    instructions_version: Annotated[str, Field(min_length=1)]
