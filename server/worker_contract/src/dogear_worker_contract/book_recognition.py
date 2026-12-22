"""The requests to read a book from a photo or from a search text, and the worker's response.

A request holds the photo or the text and nothing about who sent it. The
response holds plain strings: the core server validates them.
"""

from typing import Annotated, Literal

from pydantic import Field

from dogear_worker_contract.summary_assessment import Message

PHOTO_RECOGNITION_PATH = "/photo-recognitions"
TEXT_RECOGNITION_PATH = "/text-recognitions"
# A photo of 2 MB is 2_796_204 characters in base64: ceil(2 * 1024 * 1024 / 3) * 4.
PHOTO_BASE64_MAX_LENGTH = 2_796_204
# The bound of a search text in the domain.
TEXT_RECOGNITION_MAX_LENGTH = 200


class PhotoRecognitionRequest(Message):
    photo: Annotated[str, Field(min_length=1, max_length=PHOTO_BASE64_MAX_LENGTH)]
    media_type: Literal["image/jpeg", "image/png", "image/webp"]


class TextRecognitionRequest(Message):
    text: Annotated[str, Field(min_length=1, max_length=TEXT_RECOGNITION_MAX_LENGTH)]


class RecognitionResponse(Message):
    title: str | None
    author: str | None
    translator: str | None
    isbn: str | None
    language: str | None
    model_id: Annotated[str, Field(min_length=1)]
