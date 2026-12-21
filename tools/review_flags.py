# SPDX-License-Identifier: GPL-3.0-or-later
"""Report what the maintainer reads first in a change.

Goal: the maintainer sees at once which parts of a pull request carry the
guarantees of the project. The report compares the working copy with the
revision at which it left a base, and flags three things:

* a change of a protected path. The protected paths are the paths of
  ``.claude/protected-paths.json`` as the base holds it, so a change cannot
  unprotect a path for itself;
* a change of a dependency manifest or a lockfile, where a new dependency
  enters;
* a protected test that lost a test, lost assertions or gained a skipped
  test.

The report is Markdown on standard output: ``make review-flags`` shows it,
and CI makes it the summary of a job. It informs and fails no check, so the
exit status is non-zero only when the comparison cannot be made.

The module uses the standard library only and runs on Python 3.9.
"""

from __future__ import annotations

import argparse
import re
import sys
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from tools import privacy_check
from tools.agent_guard import PROTECTED_PATHS, groups_of, protected_patterns
from tools.context_lint import PYTHON_TEST, TYPESCRIPT_TEST, code_lines
from tools.files import committed_text
from tools.privacy_check import ConfigurationError

ADDED = "added"
CHANGED = "changed"
REMOVED = "removed"
KINDS = {"A": ADDED, "D": REMOVED}
SHORT_REVISION = 10

# The files that say what the project depends on: the packages of Python and
# of the browser app with their lockfiles, the base images and the pinned
# command-line tools.
DEPENDENCY_FILE_NAMES = frozenset(
    {"pyproject.toml", "uv.lock", "package.json", "package-lock.json", "Dockerfile"}
)
DEPENDENCY_FILES = frozenset({"tools/install_tools.py"})

PYTHON_TEST_NAME = re.compile(r"^\s*(?:async\s+)?def (test_\w+)", re.MULTILINE)
# `call_and_validate` is how Schemathesis checks an answer against the HTTP contract.
PYTHON_ASSERTION = re.compile(
    r"^\s*assert\b|\bself\.assert\w+\(|\bpytest\.raises\(|\.assert_\w+\(|\.call_and_validate\(",
    re.MULTILINE,
)
# The ways to keep a test from running, or from failing: of pytest, of unittest
# and of the module that holds the tests.
PYTHON_SKIP = re.compile(
    r"\bpytest\.mark\.(?:skip|skipif|xfail)\b|\bpytest\.(?:skip|xfail|importorskip)\("
    r"|\bunittest\.(?:skip\w*|expectedFailure)\b|\bSkipTest\b|\.skipTest\("
    r"|^\s*__test__\s*=\s*False\b",
    re.MULTILINE,
)
PYTHON_COMMENT = "#"
TYPESCRIPT_TEST_NAME = re.compile(r"\b(?:test|it)(?:\.\w+)*\(\s*([\"'`])(.+?)\1")
# `expect`, and a helper of the tests that asserts: its name starts with `expect`,
# as `expectScore` of the flow tests. The line that defines a helper asserts nothing.
TYPESCRIPT_ASSERTION = re.compile(r"(?<!\bfunction )\bexpect(?:[A-Z]\w*)?(?:\.\w+)*\(")
# The same of Playwright and of Vitest.
TYPESCRIPT_SKIP = re.compile(
    r"\b(?:test|it|describe)\.(?:skip|skipIf|runIf|fixme|todo|fail|fails)\b"
    r"|\bx(?:test|it|describe)\("
)
TYPESCRIPT_COMMENTS = ("//", "/*")


@dataclass(frozen=True)
class Change:
    path: str
    kind: str  # ADDED, CHANGED or REMOVED


@dataclass(frozen=True)
class Weakening:
    """What a protected test lost between the base and now."""

    path: str
    removed_tests: tuple[str, ...]
    assertions_before: int
    assertions_after: int
    added_skips: int

    @property
    def removed_assertions(self) -> int:
        return max(0, self.assertions_before - self.assertions_after)


@dataclass(frozen=True)
class Flags:
    base: str
    protected: Sequence[Change]
    dependencies: Sequence[Change]
    weakenings: Sequence[Weakening]


@dataclass(frozen=True)
class Inventory:
    """The names of the tests in a file, and how many assertions and skipped tests it holds."""

    names: tuple[str, ...]
    assertions: int
    skips: int


def changes_of(name_status: str, untracked: str) -> list[Change]:
    """Read what `git diff --name-status -z` lists, and the files git does not track yet.

    Each status and each file name ends with a NUL character, so a name is
    read as it is, whatever characters it holds.
    """
    changes = [Change(path, ADDED) for path in untracked.split("\0") if path]
    fields = name_status.split("\0")
    for status, path in zip(fields[::2], fields[1::2]):
        changes.append(Change(path, KINDS.get(status[:1], CHANGED)))
    return sorted(changes, key=lambda change: change.path)


def is_protected(path: str, patterns: Sequence[re.Pattern[str]]) -> bool:
    return any(pattern.match(path) for pattern in patterns)


def protected_changes(
    changes: Sequence[Change], patterns: Sequence[re.Pattern[str]]
) -> list[Change]:
    return [change for change in changes if is_protected(change.path, patterns)]


def dependency_changes(changes: Sequence[Change]) -> list[Change]:
    return [
        change
        for change in changes
        if change.path in DEPENDENCY_FILES
        or PurePosixPath(change.path).name in DEPENDENCY_FILE_NAMES
    ]


def is_test(path: str) -> bool:
    return PYTHON_TEST.search(path) is not None or TYPESCRIPT_TEST.search(path) is not None


def is_protected_test(path: str, patterns: Sequence[re.Pattern[str]]) -> bool:
    return is_test(path) and is_protected(path, patterns)


def without_comment_lines(path: str, text: str) -> str:
    """Return the lines of a test file that are code. A test in a comment does not run."""
    lines = text.splitlines()
    if path.endswith(".py"):
        kept = [line for line in lines if not line.lstrip().startswith(PYTHON_COMMENT)]
    else:
        kept = [
            line
            for _number, line, is_code in code_lines(lines)
            if is_code and not line.lstrip().startswith(TYPESCRIPT_COMMENTS)
        ]
    return "\n".join(kept)


def tests_of(path: str, text: str) -> Inventory:
    text = without_comment_lines(path, text)
    if path.endswith(".py"):
        names = tuple(PYTHON_TEST_NAME.findall(text))
        return Inventory(names, len(PYTHON_ASSERTION.findall(text)), len(PYTHON_SKIP.findall(text)))
    names = tuple(match.group(2) for match in TYPESCRIPT_TEST_NAME.finditer(text))
    assertions = len(TYPESCRIPT_ASSERTION.findall(text))
    return Inventory(names, assertions, len(TYPESCRIPT_SKIP.findall(text)))


def weakening(path: str, before: str, after: str) -> Weakening | None:
    """Compare a test file with what it was. Return None when it lost nothing.

    A test counts by its name, so a renamed test is a removed one. Assertions
    count by their number, so an assertion that moved or changed is not
    reported: the diff of the file shows it. A line that is a comment counts
    for nothing.
    """
    old, new = tests_of(path, before), tests_of(path, after)
    found = Weakening(
        path=path,
        removed_tests=tuple(sorted((Counter(old.names) - Counter(new.names)).elements())),
        assertions_before=old.assertions,
        assertions_after=new.assertions,
        added_skips=max(0, new.skips - old.skips),
    )
    lost = found.removed_tests or found.removed_assertions or found.added_skips
    return found if lost else None


# --- Report -------------------------------------------------------------------


def code(text: str) -> str:
    """Show a name from the change as code on one line, so that it writes no Markdown of its own."""
    plain = "".join(
        char if char.isprintable() else char.encode("unicode_escape").decode()
        for char in text.replace("\\", "\\\\")
    )
    return "`" + plain.replace("`", "'") + "`"


def counted(count: int, noun: str) -> str:
    return f"{count} {noun}" if count == 1 else f"{count} {noun}s"


def render_weakening(found: Weakening) -> str:
    parts: list[str] = []
    if found.removed_tests:
        names = ", ".join(code(name) for name in found.removed_tests)
        parts.append(f"{counted(len(found.removed_tests), 'test')} removed ({names})")
    if found.removed_assertions:
        parts.append(
            f"{counted(found.removed_assertions, 'assertion')} fewer"
            f" ({found.assertions_before} before, {found.assertions_after} now)"
        )
    if found.added_skips:
        parts.append(f"{counted(found.added_skips, 'test')} skipped")
    return f"- {code(found.path)}: {'; '.join(parts)}"


def section(heading: str, lines: Sequence[str]) -> list[str]:
    return [f"### {heading}", "", *(lines or ["None."]), ""]


def render(flags: Flags) -> str:
    compared = f"Compared with `{flags.base[:SHORT_REVISION]}`."
    lines = [
        "## Review flags",
        "",
        f"{compared} The flags inform the maintainer; they fail no check.",
        "",
        *section(
            "Protected paths",
            [f"- {code(change.path)} ({change.kind})" for change in flags.protected],
        ),
        *section(
            "Dependency manifests and lockfiles",
            [f"- {code(change.path)} ({change.kind})" for change in flags.dependencies],
        ),
        *section(
            "Tests and assertions removed from protected tests",
            [render_weakening(found) for found in flags.weakenings],
        ),
    ]
    return "\n".join(lines).rstrip("\n") + "\n"


# --- Git ----------------------------------------------------------------------


def text_at(root: Path, revision: str, path: str) -> str:
    """Return a file as a revision holds it, or nothing when the revision has no such file."""
    return committed_text(root, revision, path) or ""


def text_now(root: Path, path: str) -> str:
    file = root / path
    return file.read_text(encoding="utf-8", errors="replace") if file.is_file() else ""


def flags_against(base: str) -> Flags:
    """Compare the working copy with the revision at which it left the base."""
    root = Path(privacy_check.git("rev-parse", "--show-toplevel").strip())
    start = privacy_check.git("-C", str(root), "merge-base", base, "HEAD").strip()
    listed = privacy_check.git(
        "-C", str(root), "diff", "--name-status", "--no-renames", "-z", start
    )
    untracked = privacy_check.git(
        "-C", str(root), "ls-files", "--others", "--exclude-standard", "-z"
    )
    changes = changes_of(listed, untracked)
    # A base without the list has no protected path.
    groups = groups_of(text_at(root, start, PROTECTED_PATHS.as_posix()) or "{}")
    patterns = protected_patterns(glob for group in groups for glob in group.paths)
    weakenings: list[Weakening] = []
    for change in changes:
        if is_protected_test(change.path, patterns):
            before, after = text_at(root, start, change.path), text_now(root, change.path)
            found = weakening(change.path, before, after)
            if found is not None:
                weakenings.append(found)
    return Flags(
        base=start,
        protected=protected_changes(changes, patterns),
        dependencies=dependency_changes(changes),
        weakenings=weakenings,
    )


# --- Command line -------------------------------------------------------------


class Arguments(argparse.Namespace):
    """The parsed command line, typed so that no value is of an unknown type."""

    base: str = ""


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="review_flags", description="Report what the maintainer reads first in a change."
    )
    _ = parser.add_argument("base", help="the revision to compare with, for example main")
    arguments = parser.parse_args(argv, namespace=Arguments())
    try:
        flags = flags_against(arguments.base)
    except (ConfigurationError, ValueError) as error:
        print(f"review flags cannot be reported: {error}", file=sys.stderr)
        return 2
    print(render(flags), end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
