"""The ID that the log lines of one piece of work hold, in both components.

A request gets its ID from the request log. Work outside a request, such as
an assessment attempt, gets one here. A call to another component sends the
ID in a header, and that component writes it in its own lines.
"""

import re
from collections.abc import Generator
from contextlib import contextmanager
from uuid import UUID, uuid4

from dogear_logs.lines import REQUEST_ID

HEADER = "x-request-id"
USUAL_FORM = re.compile(rb"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}")


def current() -> UUID | None:
    return REQUEST_ID.get()


def header() -> dict[str, str]:
    """The header that gives the ID of this work to another component."""
    work = current()
    return {} if work is None else {HEADER: str(work)}


@contextmanager
def fresh() -> Generator[UUID]:
    """Give the work in the block an ID of its own."""
    work = uuid4()
    token = REQUEST_ID.set(work)
    try:
        yield work
    finally:
        REQUEST_ID.reset(token)


def read(value: bytes) -> UUID | None:
    """The ID in a header that another component sent, or None for any other value."""
    if USUAL_FORM.fullmatch(value) is None:
        return None
    return UUID(value.decode("ascii"))
