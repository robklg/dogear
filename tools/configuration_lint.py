# SPDX-License-Identifier: GPL-3.0-or-later
"""Check that each tool reads the one configuration of the repository.

Goal: the guarantees of a check live in one place, a protected path that
the maintainer reviews. A lint tool, a type checker and a test runner read
the configuration file nearest to the code, or the one in the directory they
run in, so a second file switches a rule off and no report shows it. The
check rejects every file that a tool of the repository reads as its
configuration, apart from the file that the repository uses, and every
table of a check in the ``pyproject.toml`` of a package.

The table below names, for each tool that ``Makefile``, ``pyproject.toml``,
``web/package.json`` and ``tools/`` run, the file names that the tool
discovers by itself. Hypothesis and beartype discover no file: the root
``conftest.py`` configures them. Alembic gets its configuration from code.

The check reads the files that git tracks and the files that git would add.
Each finding names the file and the place where the configuration lives.
The exit status is non-zero when a check fails. The module uses the standard
library only.
"""

from __future__ import annotations

import re
import sys
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from tools.context_lint import Finding
from tools.files import working_copy
from tools.privacy_check import ConfigurationError

PYPROJECT = "pyproject.toml"
ROOT_PYPROJECT = f"{PYPROJECT} at the root"
PROTECTED = "A change of that configuration is a change of a protected path"


@dataclass(frozen=True)
class Configuration:
    """The files that a tool reads as its configuration, and the one that the repository uses."""

    tool: str
    file_name: re.Pattern[str]
    place: str
    used: str = ""
    # The directories in which the tool looks for the file. Empty: in every directory.
    directories: tuple[str, ...] = ()


def table(name: str) -> str:
    return f"[tool.{name}] of {ROOT_PYPROJECT}"


CONFIGURATIONS = (
    # --- Python ---------------------------------------------------------------
    Configuration("Ruff", re.compile(r"\.?ruff\.toml"), table("ruff")),
    Configuration("the lint of Python, which is Ruff", re.compile(r"\.flake8"), table("ruff")),
    Configuration("basedpyright", re.compile(r"pyrightconfig\.json"), table("basedpyright")),
    Configuration(
        "the type check of Python, which is basedpyright",
        re.compile(r"\.?mypy\.ini"),
        table("basedpyright"),
    ),
    Configuration("pytest", re.compile(r"\.?pytest\.(?:ini|toml)"), table("pytest")),
    Configuration(
        "pytest, import-linter and coverage.py",
        re.compile(r"tox\.ini|setup\.cfg|\.coveragerc"),
        ROOT_PYPROJECT,
    ),
    Configuration(
        "import-linter", re.compile(r"\.importlinter|importlinter\.toml"), table("importlinter")
    ),
    Configuration(
        "Schemathesis",
        re.compile(r"schemathesis\.toml"),
        "the contract test, server/api/tests/contract/test_http_contract.py",
    ),
    Configuration("uv", re.compile(r"uv\.toml"), table("uv")),
    Configuration(
        "squawk", re.compile(r"\.squawk\.toml"), ".squawk.toml at the root", used=".squawk.toml"
    ),
    # --- HTTP contract and workflows --------------------------------------------
    Configuration(
        "vacuum",
        re.compile(r"vacuum\.conf\..+"),
        "the options of `contract-lint` in web/package.json",
    ),
    Configuration(
        "oasdiff", re.compile(r"\.oasdiff\..+"), "the options of `contract-diff` in the Makefile"
    ),
    Configuration(
        "actionlint",
        re.compile(r"actionlint\.ya?ml"),
        "the options of `lint` in the Makefile",
        directories=(".github",),
    ),
    Configuration(
        "Renovate",
        re.compile(r"renovate\.json5?|\.renovaterc(?:\.json5?)?"),
        ".github/renovate.json",
        used=".github/renovate.json",
        directories=(".", ".github", ".gitlab"),
    ),
    # --- Browser app ----------------------------------------------------------
    Configuration(
        "ESLint",
        re.compile(r"\.eslintrc(?:\..+)?|\.eslintignore|eslint\.config\.[cm]?[jt]s"),
        "web/eslint.config.js",
        used="web/eslint.config.js",
    ),
    Configuration(
        "dependency-cruiser",
        re.compile(r"\.dependency-cruiser[.-].+"),
        "web/.dependency-cruiser.cjs",
        used="web/.dependency-cruiser.cjs",
    ),
    Configuration(
        "Vite", re.compile(r"vite\.config\..+"), "web/vite.config.ts", used="web/vite.config.ts"
    ),
    Configuration(
        "Vitest",
        re.compile(r"vitest\.(?:config|workspace)\..+"),
        "the field `test` of web/vite.config.ts",
    ),
    Configuration(
        "Playwright",
        re.compile(r"playwright\.config\..+"),
        "web/playwright.config.ts",
        used="web/playwright.config.ts",
    ),
    Configuration(
        "TypeScript",
        re.compile(r"[jt]sconfig(?:\..+)?\.json"),
        "web/tsconfig.json",
        used="web/tsconfig.json",
    ),
    Configuration(
        "orval", re.compile(r"orval\.config\..+"), "web/orval.config.ts", used="web/orval.config.ts"
    ),
    Configuration(
        "npm", re.compile(r"\.npmrc"), "web/package.json and the options of NPM in the Makefile"
    ),
)

# A table of a tool in a `pyproject.toml`, as a header or as a dotted key.
TOOL_TABLE = re.compile(r"""^\s*(?:\[\[?\s*)?tool\s*(?:\.\s*["']?([A-Za-z0-9_-]+)|\])""")
# uv reads the sources and the build of a package from the file of the package.
PACKAGE_TOOLS = frozenset({"uv"})


def is_read(configuration: Configuration, path: str) -> bool:
    """Whether a tool reads the file at a path as its configuration."""
    file = PurePosixPath(path)
    in_reach = not configuration.directories or file.parent.as_posix() in configuration.directories
    return in_reach and configuration.file_name.fullmatch(file.name) is not None


def check_files(paths: Sequence[str]) -> Iterator[Finding]:
    for path in paths:
        for configuration in CONFIGURATIONS:
            if path != configuration.used and is_read(configuration, path):
                message = (
                    f"{configuration.tool} reads this file before the configuration of the"
                    f" repository, which lives in {configuration.place}; remove this file."
                    f" {PROTECTED}"
                )
                yield Finding(path, 1, message)


def check_package_tables(path: str, lines: Sequence[str]) -> Iterator[Finding]:
    """Reject a table of a check: a check reads the `pyproject.toml` nearest to the code."""
    for number, line in enumerate(lines, start=1):
        found = TOOL_TABLE.match(line)
        if found is None or found.group(1) in PACKAGE_TOOLS:
            continue
        name = f"[tool.{found.group(1)}]" if found.group(1) else "[tool]"
        message = (
            f"{name} in the file of a package configures a tool for this package alone; the"
            f" configuration of the checks lives in {ROOT_PYPROJECT}, and a package holds"
            f" [tool.uv] only. Remove this table. {PROTECTED}"
        )
        yield Finding(path, number, message)


def lint(root: Path, paths: Sequence[str]) -> list[Finding]:
    findings = list(check_files(paths))
    for path in paths:
        file = root / path
        if PurePosixPath(path).name == PYPROJECT and path != PYPROJECT and file.is_file():
            lines = file.read_text(encoding="utf-8", errors="replace").splitlines()
            findings.extend(check_package_tables(path, lines))
    return sorted(findings, key=lambda finding: (finding.path, finding.line))


def main() -> int:
    try:
        root, paths = working_copy()
    except ConfigurationError as error:
        print(f"configuration lint cannot run: {error}", file=sys.stderr)
        return 2
    findings = lint(root, paths)
    for finding in findings:
        print(finding.render(), file=sys.stderr)
    if findings:
        print(f"configuration lint: {len(findings)} findings.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
