# SPDX-License-Identifier: GPL-3.0-or-later
"""Check that the code owners file names every protected path, and no other.

Goal: GitHub asks the maintainer to review a pull request that changes a
protected path. The protected paths are the paths of the groups in
``.claude/protected-paths.json``. ``.github/CODEOWNERS`` holds one line for
each of them, so a path that is added to one file and forgotten in the
other is a finding.

A path is protected when the committed list or the list of the working copy
names it. A session that relaxes its own list unprotects nothing, and a new
entry is checked before it is committed. The removal of a protected path
passes once it is committed.

The exit status is non-zero when a check fails. The module uses the
standard library only.
"""

from __future__ import annotations

import sys
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

from tools import privacy_check
from tools.agent_guard import PROTECTED_PATHS, groups_of
from tools.files import committed_text, has_commit
from tools.privacy_check import ConfigurationError

CODE_OWNERS = ".github/CODEOWNERS"
COMMENT_PREFIX = "#"
OWNER_PREFIX = "@"
# The list names all of a directory as "/tools/**". The code owners file
# names it with the slash alone.
ALL_OF_DIRECTORY = "/**"
EVERYTHING = "**"


@dataclass(frozen=True)
class Finding:
    line: int
    message: str

    def render(self) -> str:
        return f"{CODE_OWNERS}:{self.line}: {self.message}"


def protected_globs(lists: Iterable[str]) -> list[str]:
    """Return the globs that the given lists of protected paths name, each once."""
    globs: list[str] = []
    for text in lists:
        for group in groups_of(text):
            globs.extend(glob for glob in group.paths if glob not in globs)
    return globs


def owned_pattern(glob: str) -> str:
    """Return the pattern of the code owners file for the glob of a protected path."""
    return glob.removesuffix(EVERYTHING) if glob.endswith(ALL_OF_DIRECTORY) else glob


def protecting_glob(pattern: str) -> str:
    return pattern + EVERYTHING if pattern.endswith("/") else pattern


def check(globs: Sequence[str], lines: Sequence[str]) -> list[Finding]:
    expected = {owned_pattern(glob): glob for glob in globs}
    named: dict[str, int] = {}
    findings: list[Finding] = []
    for number, line in enumerate(lines, start=1):
        words = line.split()
        if not words or words[0].startswith(COMMENT_PREFIX):
            continue
        pattern = words[0]
        if pattern in named:
            message = f"{pattern} is already named on line {named[pattern]}"
            findings.append(Finding(number, message))
            continue
        named[pattern] = number
        if pattern not in expected:
            message = (
                f'{pattern} is no protected path; add "{protecting_glob(pattern)}" to'
                f" a group of {PROTECTED_PATHS.as_posix()}, or remove the line"
            )
            findings.append(Finding(number, message))
        elif not any(word.startswith(OWNER_PREFIX) for word in words[1:]):
            findings.append(Finding(number, f"{pattern} has no owner; name one after the path"))
    for pattern, glob in expected.items():
        if pattern not in named:
            message = f'the protected path {glob} has no line; add "{pattern}" with its owner'
            findings.append(Finding(1, message))
    return findings


def lists_of(root: Path) -> list[str]:
    """Return the list of protected paths as committed and as the working copy holds it."""
    lists: list[str] = []
    # Without a commit, or with a list that is new, nothing is committed to read.
    committed = (
        committed_text(root, "HEAD", PROTECTED_PATHS.as_posix()) if has_commit(root) else None
    )
    if committed is not None:
        lists.append(committed)
    if (root / PROTECTED_PATHS).is_file():
        lists.append((root / PROTECTED_PATHS).read_text(encoding="utf-8"))
    return lists


def main() -> int:
    try:
        root = Path(privacy_check.git("rev-parse", "--show-toplevel").strip())
        globs = protected_globs(lists_of(root))
    except (ConfigurationError, ValueError) as error:
        print(f"the code owners check cannot run: {error}", file=sys.stderr)
        return 2
    file = root / CODE_OWNERS
    lines = file.read_text(encoding="utf-8").splitlines() if file.is_file() else []
    findings = check(globs, lines)
    for finding in findings:
        print(finding.render(), file=sys.stderr)
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
