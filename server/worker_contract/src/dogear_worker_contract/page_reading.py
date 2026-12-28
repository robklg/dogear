"""The request to read the pages of a book on a photo, and the worker's response.

The request holds the photo and the language of the book, and nothing about
who sent it. The response holds the pages that a model read.
"""

from typing import Annotated, Literal

from pydantic import Field

from dogear_worker_contract.book_recognition import PHOTO_BASE64_MAX_LENGTH
from dogear_worker_contract.message import Message

PAGE_READING_PATH = "/page-readings"
PAGES_PER_PHOTO = 2
# The bounds of a page in the domain.
PAGE_TEXT_MAX_LENGTH = 10_000
PAGE_NUMBER_MAX = 100_000

type Framing = Literal["whole", "partial", "clipped"]
type Legibility = Literal["clear", "partly", "poor"]
# The edge of the photo at which the top of a page lies.
type Orientation = Literal["top", "right", "bottom", "left"]


class PageReadingRequest(Message):
    photo: Annotated[str, Field(min_length=1, max_length=PHOTO_BASE64_MAX_LENGTH)]
    media_type: Literal["image/jpeg", "image/png", "image/webp"]
    language: Annotated[str, Field(pattern="^[a-z]{2}$")]


class ReadPage(Message):
    number: Annotated[int, Field(ge=1, le=PAGE_NUMBER_MAX)] | None
    # Empty for a page with only a picture, and for a blank page.
    text: Annotated[str, Field(max_length=PAGE_TEXT_MAX_LENGTH)]
    framing: Framing
    legibility: Legibility
    # None where the page reader names none.
    orientation: Orientation | None = None


class PageReadingResponse(Message):
    pages: Annotated[list[ReadPage], Field(max_length=PAGES_PER_PHOTO)]
    model_id: Annotated[str, Field(min_length=1)]
