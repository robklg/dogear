"""Where the log lines of a process go."""

import logging
from typing import override

from dogear_logs.lines import FIELDS, JsonLines

# The loggers of the HTTP server.
HTTP_SERVER = ("uvicorn", "uvicorn.error")
# The HTTP server's own line for a request. `dogear_logs.requests` writes that line.
HTTP_SERVER_REQUESTS = "uvicorn.access"


class WorthALine(logging.Filter):
    """Leaves out a line of a library below level warning: without its values it says nothing.

    The lines of the HTTP server stay. They say that the process started and stopped.
    """

    @override
    def filter(self, record: logging.LogRecord) -> bool:
        own = FIELDS in record.__dict__ or record.name.startswith(HTTP_SERVER)
        return own or record.levelno >= logging.WARNING


# The HTTP server applies this configuration of the standard library before
# its first line, in every process that it starts: every log line goes to
# standard output, one JSON object each.
CONFIGURATION: dict[str, object] = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"json": {"()": JsonLines}},
    "filters": {"worth_a_line": {"()": WorthALine}},
    "handlers": {
        "standard_output": {
            "class": "logging.StreamHandler",
            "stream": "ext://sys.stdout",
            "formatter": "json",
            "filters": ["worth_a_line"],
        }
    },
    "root": {"level": "INFO", "handlers": ["standard_output"]},
    "loggers": {
        **{name: {"handlers": [], "propagate": True} for name in HTTP_SERVER},
        HTTP_SERVER_REQUESTS: {"handlers": [], "propagate": False},
    },
}
