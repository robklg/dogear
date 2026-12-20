"""Where the log lines of a process go."""

import logging
import sys
from typing import override

from dogear_logs.lines import FIELDS, JsonLines

# The loggers of the HTTP server, which configures them before it loads the app.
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


def configure() -> None:
    """Send every log line of the process to standard output, one JSON object each."""
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonLines())
    handler.addFilter(WorthALine())
    logging.basicConfig(level=logging.INFO, handlers=[handler], force=True)
    for name in HTTP_SERVER:
        library = logging.getLogger(name)
        library.handlers.clear()
        library.propagate = True
    logging.getLogger(HTTP_SERVER_REQUESTS).disabled = True
