"""The logger of the core server and the assessment worker.

A log line is an event name and fields. A field is an ID, a number, a code
that is written out in the source, or an exception, of which the line holds
the classes. The type checker refuses a name, a title and the text of a
summary, so no line holds what a person wrote.
"""

import logging
import sys
from dataclasses import dataclass
from typing import LiteralString
from uuid import UUID

from dogear_logs.lines import fields as extra

type Field = UUID | int | float | bool | LiteralString | BaseException | None


@dataclass(frozen=True, slots=True)
class Logger:
    name: str

    def info(self, event: LiteralString, **fields: Field) -> None:
        """Something happened as intended."""
        logging.getLogger(self.name).info(event, extra=extra(**fields))

    def warning(self, event: LiteralString, **fields: Field) -> None:
        """An expected outcome that the app repairs itself, such as an outage of another service."""
        logging.getLogger(self.name).warning(event, extra=extra(**fields))

    def error(self, event: LiteralString, **fields: Field) -> None:
        """A fault outside an `except` block, or an outcome that the app does not repair itself."""
        logging.getLogger(self.name).error(event, extra=extra(**fields))

    def exception(self, event: LiteralString, **fields: Field) -> None:
        """A fault. Call it in an `except` block: the line holds the exception that is handled."""
        logging.getLogger(self.name).error(event, exc_info=sys.exception(), extra=extra(**fields))


def get_logger(name: str) -> Logger:
    return Logger(name)


def quiet(library: str) -> None:
    """Hold a library to warnings: its debug and info lines can quote a photo or a text."""
    logging.getLogger(library).setLevel(logging.WARNING)
