"""The request to name the hard words of a passage, and the worker's response.

The request holds the passage, the language of the book and the ages that the
words are hard for, and nothing else about the reader.
"""

from typing import Annotated

from pydantic import Field

from dogear_worker_contract.assessment import AGE_MAX, Word
from dogear_worker_contract.message import Message
from dogear_worker_contract.story_notes import PART_MAX_LENGTH, PARTS_MAX

HARD_WORDS_PATH = "/hard-words"
# The most words that one answer names.
HARD_WORDS_MAX = 100


class HardWordsRequest(Message):
    language: Annotated[str, Field(pattern="^[a-z]{2}$")]
    # The parts of the passage in their order.
    passage: Annotated[
        list[Annotated[str, Field(min_length=1, max_length=PART_MAX_LENGTH)]],
        Field(min_length=1, max_length=PARTS_MAX),
    ]
    youngest: Annotated[int, Field(ge=0, le=AGE_MAX)]
    oldest: Annotated[int, Field(ge=0, le=AGE_MAX)] | None


class HardWordsResponse(Message):
    # The hardest first.
    words: Annotated[list[Word], Field(max_length=HARD_WORDS_MAX)]
    model_id: Annotated[str, Field(min_length=1)]
    instructions_version: Annotated[str, Field(min_length=1)]
