"""The request to retell the story notes of one reading session, and the worker's response.

The request holds notes and a language, and nothing about who read.
"""

from typing import Annotated

from pydantic import Field

from dogear_worker_contract.story_notes import StoryNotes
from dogear_worker_contract.summary_assessment import Message

RETELLING_PATH = "/retellings"
RETELLING_MAX_LENGTH = 1000


class RetellingRequest(Message):
    # The language of the retelling. The notes are in the language of the book.
    language: Annotated[str, Field(pattern="^[a-z]{2}$")]
    notes: StoryNotes


class RetellingResponse(Message):
    text: Annotated[str, Field(min_length=1, max_length=RETELLING_MAX_LENGTH)]
    model_id: Annotated[str, Field(min_length=1)]
    instructions_version: Annotated[str, Field(min_length=1)]
