"""The fault boundary of a request, and the line that every request leaves."""

import logging
from collections.abc import Awaitable, Callable, MutableMapping, Sequence
from dataclasses import dataclass
from time import perf_counter
from typing import Protocol, TypeGuard, TypeIs, runtime_checkable
from uuid import UUID, uuid4

from dogear_logs import request_id as ids
from dogear_logs.lines import REQUEST_ID, fields

type Scope = MutableMapping[str, object]
type Message = MutableMapping[str, object]
type Receive = Callable[[], Awaitable[Message]]
type Send = Callable[[Message], Awaitable[None]]
type App = Callable[[Scope, Receive, Send], Awaitable[None]]

logger = logging.getLogger(__name__)

REQUEST_ID_HEADER = ids.HEADER.encode()
INTERNAL_SERVER_ERROR = 500
# The answer to a fault, as the HTTP contract lists it.
FAULT_BODY = b'{"code":"internal_error"}'
METHODS = frozenset({"DELETE", "GET", "HEAD", "OPTIONS", "PATCH", "POST", "PUT"})


@runtime_checkable
class Route(Protocol):
    """What the web framework notes in the scope when a route matches."""

    path: str


@dataclass(slots=True)
class Answer:
    """Adds the ID of the request to the answer and notes its status."""

    send: Send
    request_id: UUID
    status: int | None = None

    async def __call__(self, message: Message) -> None:
        if message["type"] == "http.response.start":
            status = message["status"]
            self.status = status if isinstance(status, int) else None
            headers = message.get("headers")
            if is_list(headers):
                message = {**message, "headers": [*headers, self.header()]}
        await self.send(message)

    def header(self) -> tuple[bytes, bytes]:
        return (REQUEST_ID_HEADER, str(self.request_id).encode())

    async def fault(self) -> None:
        self.status = INTERNAL_SERVER_ERROR
        headers = [(b"content-type", b"application/json"), self.header()]
        await self.send(
            {"type": "http.response.start", "status": INTERNAL_SERVER_ERROR, "headers": headers}
        )
        await self.send({"type": "http.response.body", "body": FAULT_BODY})


def is_list(value: object) -> TypeIs[list[object]]:
    return isinstance(value, list)


def is_header(value: object) -> TypeGuard[Sequence[bytes]]:
    """A header of a request: its name and its value."""
    match value:
        case (bytes(), bytes()):
            return True
        case _:
            return False


def received_id(scope: Scope) -> UUID | None:
    """The ID that the caller sent in a header, when it is one."""
    headers = scope.get("headers")
    for header in headers if is_list(headers) else []:
        if is_header(header) and header[0] == REQUEST_ID_HEADER:
            return ids.read(header[1])
    return None


def described(scope: Scope) -> dict[str, object]:
    """The method and the route of a request. The path can hold what a person typed."""
    method = scope.get("method")
    route = scope.get("route")
    return {
        "method": method if method in METHODS else "OTHER",
        "route": route.path if isinstance(route, Route) else None,
    }


@dataclass(frozen=True, slots=True)
class RequestLog:
    """ASGI middleware around a whole app.

    Every request gets an ID, which its answer carries in a header, and
    leaves one line. A fault is answered with status 500 and the code
    `internal_error`; its line is at level error.

    A component that only another component calls accepts the ID of its
    caller, so the lines of both hold one ID.
    """

    app: App
    accepts_request_id: bool = False

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        received = received_id(scope) if self.accepts_request_id else None
        request_id = received or uuid4()
        answer = Answer(send, request_id)
        token = REQUEST_ID.set(request_id)
        start = perf_counter()
        try:
            await self.app(scope, receive, answer)
        except Exception:
            began = answer.status is not None
            if not began:
                await answer.fault()
            logger.exception("request_failed", extra=line(scope, answer, start))
            if began:
                raise
        else:
            logger.info("request", extra=line(scope, answer, start))
        finally:
            REQUEST_ID.reset(token)


def line(scope: Scope, answer: Answer, start: float) -> dict[str, object]:
    duration_ms = round((perf_counter() - start) * 1000)
    return dict(fields(**described(scope), status=answer.status, duration_ms=duration_ms))
