"""The request to read the underlines on a photo of pages, and the worker's response.

The request holds the photo, and nothing about who sent it. The response holds
the words that a model saw a line under.
"""

from typing import Annotated, Literal

from pydantic import Field

from dogear_worker_contract.assessment import Word
from dogear_worker_contract.book_recognition import PHOTO_BASE64_MAX_LENGTH
from dogear_worker_contract.message import Message

UNDERLINES_PATH = "/underlines"
# The most words that one answer names.
UNDERLINED_MAX = 100


class UnderlinesRequest(Message):
    photo: Annotated[str, Field(min_length=1, max_length=PHOTO_BASE64_MAX_LENGTH)]
    media_type: Literal["image/jpeg", "image/png", "image/webp"]


class UnderlinesResponse(Message):
    words: Annotated[list[Word], Field(max_length=UNDERLINED_MAX)]
    model_id: Annotated[str, Field(min_length=1)]
    instructions_version: Annotated[str, Field(min_length=1)]
