import json
import logging
import logging.config
from collections.abc import Generator
from contextlib import contextmanager
from uuid import UUID

import pytest

from dogear_logs.events import get_logger, quiet
from dogear_logs.setup import CONFIGURATION

LIBRARIES = ("uvicorn", "uvicorn.error", "uvicorn.access")
SUMMARY = UUID(int=301)


@contextmanager
def configured() -> Generator[None]:
    """Configure the log lines as the HTTP server does at its start, and put back what was there."""
    root = logging.getLogger()
    libraries = [logging.getLogger(name) for name in LIBRARIES]
    level, handlers = root.level, root.handlers[:]
    before = [(library.handlers[:], library.propagate, library.disabled) for library in libraries]
    logging.config.dictConfig(CONFIGURATION)
    try:
        yield
    finally:
        root.setLevel(level)
        root.handlers[:] = handlers
        for library, state in zip(libraries, before, strict=True):
            library.handlers[:], library.propagate, library.disabled = state


def test_a_line_at_level_info_goes_to_standard_output_as_json(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with configured():
        get_logger("dogear_logs.tests").info("assessment_recorded", summary=SUMMARY)

    captured = capsys.readouterr()
    assert captured.out.count("\n") == 1
    assert json.loads(captured.out)["event"] == "assessment_recorded"
    assert captured.err == ""


def test_the_lines_of_the_http_server_take_the_same_form(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with configured():
        logging.getLogger("uvicorn.error").warning("Invalid HTTP request received.")

    assert json.loads(capsys.readouterr().out)["message"] == "Invalid HTTP request received."


def test_a_library_writes_no_line_below_level_warning(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with configured():
        logging.getLogger("uvicorn.error").info("Application startup complete.")
        logging.getLogger("httpx").info("HTTP Request: %s", "POST")
        logging.getLogger("httpx").warning("slow")

    first, second = capsys.readouterr().out.splitlines()
    assert json.loads(first)["message"] == "Application startup complete."
    assert json.loads(second)["message"] == "slow"


def test_the_http_server_writes_no_line_of_its_own_for_a_request(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with configured():
        logging.getLogger("uvicorn.access").info("%s %s %d", "GET", "/", 200)

    assert capsys.readouterr().out == ""


@pytest.mark.requirement("PRIV-005")
def test_a_library_that_logs_its_requests_is_held_to_warnings() -> None:
    library = logging.getLogger("a_library_of_tests")
    before = library.level

    quiet(library.name)

    try:
        assert not library.isEnabledFor(logging.INFO)
        assert library.isEnabledFor(logging.WARNING)
    finally:
        library.setLevel(before)
