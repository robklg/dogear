"""The form of a log line: one JSON object without a message of an exception.

Code outside this package writes a line through `dogear_logs.events`.
"""

import json
import logging
import traceback
from collections.abc import Mapping
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import override
from uuid import UUID

# Set while a request is handled. Every line written meanwhile holds it.
REQUEST_ID: ContextVar[UUID | None] = ContextVar("dogear_request_id", default=None)
# The attribute of a log record that holds the fields of the line.
FIELDS = "dogear_fields"
# Causes beyond this many are left out.
MOST_CAUSES = 10


@dataclass(frozen=True, slots=True)
class Fields:
    """The fields of one line, and the request during which it was written."""

    values: Mapping[str, object]
    request_id: UUID | None


def fields(**values: object) -> dict[str, Fields]:
    """The `extra` argument of a log call of the standard library."""
    return {FIELDS: Fields(values, REQUEST_ID.get())}


def with_causes(error: BaseException) -> list[BaseException]:
    """An exception and what caused it, the exception itself first."""
    errors: list[BaseException] = []
    current: BaseException | None = error
    while current is not None and len(errors) < MOST_CAUSES:
        errors.append(current)
        current = current.__cause__ or (
            None if current.__suppress_context__ else current.__context__
        )
    return errors


def class_name(error: BaseException) -> str:
    kind = type(error)
    return (
        kind.__qualname__
        if kind.__module__ == "builtins"
        else f"{kind.__module__}.{kind.__qualname__}"
    )


def classes(error: BaseException) -> list[str]:
    return [class_name(part) for part in with_causes(error)]


def stack(error: BaseException) -> list[str]:
    """The places in the code that the exception passed, without the values there."""
    frames = traceback.extract_tb(error.__traceback__)
    return [f"{frame.filename}:{frame.lineno} {frame.name}" for frame in frames]


def fault(error: BaseException) -> list[dict[str, object]]:
    return [{"class": class_name(part), "stack": stack(part)} for part in with_causes(error)]


def line_of(record: logging.LogRecord) -> dict[str, object]:
    """The content of the line of a record.

    A record of this package has an event and fields. A record of a library
    has the text of its message as the source wrote it, without the values.
    """
    own: object = record.__dict__.get(FIELDS)
    line: dict[str, object] = {
        "time": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds"),
        "level": record.levelname.lower(),
        "logger": record.name,
        "event" if isinstance(own, Fields) else "message": str(record.msg),
    }
    request_id = own.request_id if isinstance(own, Fields) else REQUEST_ID.get()
    if request_id is not None:
        line["request_id"] = request_id
    if isinstance(own, Fields):
        for name, value in own.values.items():
            # A field replaces no fixed part of the line.
            _ = line.setdefault(name, classes(value) if isinstance(value, BaseException) else value)
    error = record.exc_info[1] if record.exc_info else None
    if error is not None:
        line["fault"] = fault(error)
    return line


class JsonLines(logging.Formatter):
    @override
    def format(self, record: logging.LogRecord) -> str:
        return json.dumps(line_of(record), default=str)
