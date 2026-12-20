# SPDX-License-Identifier: GPL-3.0-or-later
"""Check that the code owners file names every protected path, and no other.

Goal: GitHub asks the maintainer to review a pull request that changes a
protected path. The protected paths are the ``Edit(...)`` entries of
``permissions.ask`` in ``.claude/settings.json``. ``.github/CODEOWNERS``
holds one line for each of them, so a path that is added to one file and
forgotten in the other is a finding.

A path is protected when the committed settings or the settings of the
working copy name it. A session that relaxes its own settings unprotects
nothing, and a new entry is checked before it is committed. The removal of
a protected path passes once it is committed.

The exit status is non-zero when a check fails. The module uses the
standard library only.
"""

from __future__ import annotations

import sys
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

from tools import privacy_check
from tools.agent_guard import EDIT_RULE, SETTINGS, ask_rules, parse_json
from tools.files import committed_text, has_commit
from tools.privacy_check import ConfigurationError

CODE_OWNERS = ".github/CODEOWNERS"
COMMENT_PREFIX = "#"
OWNER_PREFIX = "@"
# An ask rule names all of a directory as "/tools/**". The code owners file
# names it with the slash alone.
ALL_OF_DIRECTORY = "/**"
EVERYTHING = "**"


@dataclass(frozen=True)
class Finding:
    line: int
    message: str

    def render(self) -> str:
        return f"{CODE_OWNERS}:{self.line}: {self.message}"


def protected_globs(settings: Iterable[str]) -> list[str]:
    """Return the globs that the ``Edit(...)`` ask rules of the given settings name, each once."""
    globs: list[str] = []
    for text in settings:
        for rule in ask_rules(parse_json(text)):
            match = EDIT_RULE.match(rule)
            if match is not None and match.group(1) not in globs:
                globs.append(match.group(1))
    return globs


def owned_pattern(glob: str) -> str:
    """Return the pattern of the code owners file for the glob of an ask rule."""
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
                f'{pattern} is no protected path; add "Edit({protecting_glob(pattern)})" to'
                f" permissions.ask in {SETTINGS.as_posix()}, or remove the line"
            )
            findings.append(Finding(number, message))
        elif not any(word.startswith(OWNER_PREFIX) for word in words[1:]):
            findings.append(Finding(number, f"{pattern} has no owner; name one after the path"))
    for pattern, glob in expected.items():
        if pattern not in named:
            message = f'the protected path {glob} has no line; add "{pattern}" with its owner'
            findings.append(Finding(1, message))
    return findings


def settings_of(root: Path) -> list[str]:
    """Return the settings as committed and as the working copy holds them."""
    settings: list[str] = []
    # Without a commit, or with settings that are new, nothing is committed to read.
    committed = committed_text(root, "HEAD", SETTINGS.as_posix()) if has_commit(root) else None
    if committed is not None:
        settings.append(committed)
    if (root / SETTINGS).is_file():
        settings.append((root / SETTINGS).read_text(encoding="utf-8"))
    return settings


def main() -> int:
    try:
        root = Path(privacy_check.git("rev-parse", "--show-toplevel").strip())
        globs = protected_globs(settings_of(root))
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
