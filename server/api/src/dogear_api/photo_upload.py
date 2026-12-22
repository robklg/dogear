"""The bound of a photo upload, held before the body is read into memory.

The generated server reads a whole body. This middleware reads the body of the
photo route up to the bound, refuses a larger one at once, and gives the rest
of the app the bytes it read.
"""

from collections.abc import Awaitable, Callable, MutableMapping, Sequence
from dataclasses import dataclass
from typing import TypeGuard, TypeIs

from dogear_domain.books import PHOTO_MAX_BYTES

type Scope = MutableMapping[str, object]
type Message = MutableMapping[str, object]
type Receive = Callable[[], Awaitable[Message]]
type Send = Callable[[Message], Awaitable[None]]
type App = Callable[[Scope, Receive, Send], Awaitable[None]]

PHOTO_PATH = "/books/photo-recognitions"
# A photo of the bound in base64 is 4 characters for each 3 bytes, rounded up.
BASE64_MAX_LENGTH = (PHOTO_MAX_BYTES + 2) // 3 * 4
# The braces, the names and the media type around the photo.
ENVELOPE_MAX_LENGTH = 1024
BODY_MAX_BYTES = BASE64_MAX_LENGTH + ENVELOPE_MAX_LENGTH
UNPROCESSABLE = 422
TOO_LARGE = b'{"code":"book_photo_too_large"}'


def is_list(value: object) -> TypeIs[list[object]]:
    return isinstance(value, list)


def is_header(value: object) -> TypeGuard[Sequence[bytes]]:
    match value:
        case (bytes(), bytes()):
            return True
        case _:
            return False


async def refuse(send: Send, body: bytes) -> None:
    headers = [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]
    await send({"type": "http.response.start", "status": UNPROCESSABLE, "headers": headers})
    await send({"type": "http.response.body", "body": body})


def header(scope: Scope, name: bytes) -> bytes | None:
    headers = scope.get("headers")
    for each in headers if is_list(headers) else []:
        if is_header(each) and each[0] == name:
            return each[1]
    return None


def declared_size(scope: Scope) -> int | None:
    value = header(scope, b"content-length")
    return int(value) if value is not None and value.isdigit() else None


def is_photo_request(scope: Scope, prefix: str) -> bool:
    return (
        scope["type"] == "http"
        and scope["method"] == "POST"
        and scope["path"] == prefix + PHOTO_PATH
    )


async def read_bounded(receive: Receive) -> bytes | None:
    """The body, or None when it is larger than the bound or the caller left."""
    chunks: list[bytes] = []
    size = 0
    while True:
        message = await receive()
        chunk = message.get("body", b"")
        if message["type"] != "http.request" or not isinstance(chunk, bytes):
            return None
        size += len(chunk)
        if size > BODY_MAX_BYTES:
            return None
        chunks.append(chunk)
        if not message.get("more_body", False):
            return b"".join(chunks)


@dataclass(frozen=True, slots=True)
class PhotoUpload:
    """ASGI middleware: the photo route reads at most the bound."""

    app: App
    prefix: str

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if not is_photo_request(scope, self.prefix):
            await self.app(scope, receive, send)
            return
        declared = declared_size(scope)
        if declared is not None and declared > BODY_MAX_BYTES:
            await refuse(send, TOO_LARGE)
            return
        body = await read_bounded(receive)
        if body is None:
            await refuse(send, TOO_LARGE)
            return
        replayed = False

        async def replay() -> Message:
            nonlocal replayed
            if not replayed:
                replayed = True
                return {"type": "http.request", "body": body, "more_body": False}
            return await receive()

        await self.app(scope, replay, send)
