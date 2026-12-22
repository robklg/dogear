"""Photos that an LLM reads: of a book cover, or of the pages of a book."""

from dataclasses import dataclass
from typing import Literal

from dogear_domain.rejection import Rejected

JPEG_SIGNATURE = b"\xff\xd8\xff"
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
PHOTO_MAX_BYTES = 2 * 1024 * 1024

type PhotoMediaType = Literal["image/jpeg", "image/png", "image/webp"]
type PhotoFault = Literal["too_large", "malformed"]


@dataclass(frozen=True, slots=True)
class Photo:
    """A photo, as one of the formats that the LLM reads."""

    content: bytes
    media_type: PhotoMediaType


def media_type_of(content: bytes) -> PhotoMediaType | None:
    if content.startswith(JPEG_SIGNATURE):
        return "image/jpeg"
    if content.startswith(PNG_SIGNATURE):
        return "image/png"
    if content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        return "image/webp"
    return None


def parse_photo(content: bytes) -> Photo | Rejected[PhotoFault]:
    """A photo is a JPEG, a PNG or a WebP of at most 2 MiB. The size is checked first."""
    if len(content) > PHOTO_MAX_BYTES:
        return Rejected("too_large")
    media_type = media_type_of(content)
    if media_type is None:
        return Rejected("malformed")
    return Photo(content=content, media_type=media_type)
