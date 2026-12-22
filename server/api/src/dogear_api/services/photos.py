"""The bytes of a photo that arrives in base64."""

import base64
import re

# Standard base64 with its padding: the decoder then never raises.
BASE64 = re.compile(r"[A-Za-z0-9+/]*={0,2}")
BASE64_BLOCK = 4
PHOTO_MEDIA_TYPES = frozenset({"image/jpeg", "image/png", "image/webp"})


def decoded(photo: str, media_type: str) -> bytes | None:
    """The bytes, or None when the request holds no photo of a known format."""
    if media_type not in PHOTO_MEDIA_TYPES:
        return None
    if len(photo) % BASE64_BLOCK or not BASE64.fullmatch(photo):
        return None
    return base64.b64decode(photo, validate=True)
