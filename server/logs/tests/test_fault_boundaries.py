"""A fault rises to one of two places, and nothing on its way catches it.

An `except` between the place where a fault begins and the place that writes
its log line can turn the fault into a fallback that nobody sees. The files
below are the only hand-written ones that handle an exception. To handle one
in another file, return the expected outcome as a `Rejected` value, or ask
the person to add the file here with its reason.
"""

import ast
from pathlib import Path

import pytest

SERVER = Path(__file__).parents[2]
# Written by `make generate`.
GENERATED = ("api/src/dogear_api/server/", "api/src/dogear_api/models.py")

# Each file with the one thing that it handles.
HANDLES_AN_EXPECTED_OUTCOME = {
    "adapters/src/dogear_adapters/open_library.py": "an outage of the book catalogue",
    "adapters/src/dogear_adapters/passwords.py": "a password that does not match its hash",
    "adapters/src/dogear_adapters/postgres/storage.py": "an outage of the database, when asked",
    "adapters/src/dogear_adapters/wiktionary.py": "an outage of the dictionary",
    "adapters/src/dogear_adapters/worker_client.py": "an outage of the assessment worker",
    "worker/src/dogear_worker/assessment.py": "an assessment outside the worker contract",
    "worker/src/dogear_worker/providers/anthropic_assessor.py": "an outage of Anthropic",
    "worker/src/dogear_worker/recognition.py": "a recognition outside the worker contract",
    "worker/src/dogear_worker/page_reading.py": "pages outside the worker contract",
    "worker/src/dogear_worker/page_breaks.py": "a check of a page break that takes too long",
    "worker/src/dogear_worker/story_notes.py": "story notes outside the worker contract",
    "worker/src/dogear_worker/retelling.py": "a retelling outside the worker contract",
    "worker/src/dogear_worker/providers/anthropic_reteller.py": "an outage of Anthropic",
    "worker/src/dogear_worker/app.py": "a photo that is no base64",
    "worker/src/dogear_worker/providers/anthropic_note_writer.py": "an outage of Anthropic",
    "worker/src/dogear_worker/providers/anthropic_recogniser.py": "an outage of Anthropic",
    "worker/src/dogear_worker/providers/anthropic_page_break_checker.py": "an outage of Anthropic",
    "worker/src/dogear_worker/providers/anthropic_page_reader.py": "an outage of Anthropic",
    "worker/src/dogear_worker/hard_words.py": "hard words outside the worker contract",
    "worker/src/dogear_worker/underlines.py": "underlines outside the worker contract",
    "worker/src/dogear_worker/providers/anthropic_hard_word_finder.py": "an outage of Anthropic",
    "worker/src/dogear_worker/providers/anthropic_underline_finder.py": "an outage of Anthropic",
    "api/src/dogear_api/composition.py": "the end of background work that the server cancels",
}
# Each catches every exception, writes one log line at level error and goes on.
HANDLES_EVERY_FAULT = {
    "api/src/dogear_api/background.py": "a fault in background work",
    "logs/src/dogear_logs/requests.py": "a fault in a request",
}
MAY_HANDLE = HANDLES_AN_EXPECTED_OUTCOME | HANDLES_EVERY_FAULT
EVERY_EXCEPTION = frozenset({"Exception", "BaseException"})


def name_of(path: Path) -> str:
    return path.relative_to(SERVER).as_posix()


SOURCES = sorted(
    path for path in SERVER.glob("*/src/**/*.py") if not name_of(path).startswith(GENERATED)
)


def last_name(expression: ast.expr) -> str:
    if isinstance(expression, ast.Attribute):
        return expression.attr
    if isinstance(expression, ast.Name):
        return expression.id
    return ""


def caught(handler: ast.ExceptHandler) -> list[str]:
    """The classes that a handler names. A handler that names none catches every exception."""
    if handler.type is None:
        return ["BaseException"]
    if isinstance(handler.type, ast.Tuple):
        return [last_name(element) for element in handler.type.elts]
    return [last_name(handler.type)]


def handled(path: Path) -> list[str]:
    """Every class that the file catches or suppresses."""
    classes: list[str] = []
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.ExceptHandler):
            classes.extend(caught(node))
        elif isinstance(node, ast.Call) and last_name(node.func) == "suppress":
            classes.extend(last_name(argument) for argument in node.args)
    return classes


def test_the_server_has_source_files_and_every_listed_file_exists() -> None:
    assert SOURCES
    assert set(MAY_HANDLE) <= {name_of(path) for path in SOURCES}


@pytest.mark.parametrize("path", SOURCES, ids=name_of)
def test_only_a_listed_file_handles_an_exception(path: Path) -> None:
    classes = handled(path)

    if name_of(path) in MAY_HANDLE:
        assert classes, "the file handles no exception, so it leaves the list"
    else:
        assert classes == [], "return a Rejected value, or ask the person to list the file"


@pytest.mark.parametrize("path", SOURCES, ids=name_of)
def test_only_the_two_fault_boundaries_catch_every_exception(path: Path) -> None:
    catches_every_exception = bool(EVERY_EXCEPTION.intersection(handled(path)))

    assert catches_every_exception == (name_of(path) in HANDLES_EVERY_FAULT)
