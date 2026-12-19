"""The domain and the derived calculations are synchronous pure functions.

Time and new identifiers arrive as arguments, so every result follows from
the inputs alone and a test needs no clock and no fake.
"""

import ast
from pathlib import Path

import pytest

SERVER = Path(__file__).parents[2]
PURE_PACKAGES = (SERVER / "domain/src/dogear_domain", SERVER / "derived/src/dogear_derived")
SOURCES = sorted(path for package in PURE_PACKAGES for path in package.rglob("*.py"))
CLOCKS_AND_GENERATORS = frozenset(
    {"now", "today", "utcnow", "uuid1", "uuid4", "uuid6", "uuid7", "uuid8"}
)


def called_name(call: ast.Call) -> str:
    function = call.func
    if isinstance(function, ast.Attribute):
        return function.attr
    if isinstance(function, ast.Name):
        return function.id
    return ""


def name_of(path: Path) -> str:
    return str(path.relative_to(SERVER))


def nodes(path: Path) -> list[ast.AST]:
    return list(ast.walk(ast.parse(path.read_text(encoding="utf-8"))))


def test_the_pure_packages_have_source_files() -> None:
    assert SOURCES


@pytest.mark.parametrize("path", SOURCES, ids=name_of)
def test_pure_code_defines_no_coroutine(path: Path) -> None:
    coroutines = [node.name for node in nodes(path) if isinstance(node, ast.AsyncFunctionDef)]

    assert coroutines == []


@pytest.mark.parametrize("path", SOURCES, ids=name_of)
def test_pure_code_reads_no_clock_and_draws_no_identifier(path: Path) -> None:
    calls = [called_name(node) for node in nodes(path) if isinstance(node, ast.Call)]

    assert CLOCKS_AND_GENERATORS.intersection(calls) == set()
