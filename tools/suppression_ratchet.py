# SPDX-License-Identifier: GPL-3.0-or-later
"""Reject a suppression comment that the maintainer has not recorded.

Goal: the type checker and the linters keep their guarantees. A suppression
comment hides a finding from a check, so each one is a decision of a person.
The record is ``tools/suppressions.txt``: a path, a count and the reason. In
a migration, the comment that hides a statement from the migration lint is
such a suppression.

The exit status is non-zero when a file holds more suppressions than
recorded. The module uses the standard library only.
"""

from __future__ import annotations

import re
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from tools.files import GENERATED, working_copy
from tools.migration_lint import APPROVED, MIGRATIONS
from tools.privacy_check import ConfigurationError

RECORD = "tools/suppressions.txt"

SUPPRESSIONS = {
    (".py",): re.compile(
        r"#\s*(?:type:\s*ignore|pyright:\s*\w|noqa\b|ruff:\s*noqa|pragma:\s*no cover)"
    ),
    (".ts", ".tsx", ".js", ".mjs", ".cjs"): re.compile(
        r"@ts-(?:ignore|expect-error|nocheck)|eslint-disable"
    ),
}
# The comment before a statement that squawk or the migration lint then skips.
HIDDEN_STATEMENT = re.compile(rf"squawk-ignore|{re.escape(APPROVED)}")
MIGRATION_FILES = MIGRATIONS.rsplit("/", 1)[0] + "/"
RECORD_LINE = re.compile(r"^(\S+)\s+(\d+)\s+\S")


@dataclass(frozen=True)
class Finding:
    path: str
    line: int
    message: str

    def render(self) -> str:
        return f"{self.path}:{self.line}: {self.message}"


def parse_record(lines: Sequence[str]) -> tuple[dict[str, int], list[Finding]]:
    recorded: dict[str, int] = {}
    findings: list[Finding] = []
    for number, line in enumerate(lines, start=1):
        if not line.strip() or line.startswith("#"):
            continue
        match = RECORD_LINE.match(line)
        if match is None:
            message = "a record needs a path, a count and a reason"
            findings.append(Finding(RECORD, number, message))
        else:
            recorded[match.group(1)] = int(match.group(2))
    return recorded, findings


def suppression_lines(path: str, text: str) -> list[int]:
    patterns = [pattern for suffixes, pattern in SUPPRESSIONS.items() if path.endswith(suffixes)]
    if path.startswith(MIGRATION_FILES):
        patterns.append(HIDDEN_STATEMENT)
    return [
        number
        for number, line in enumerate(text.splitlines(), start=1)
        if any(pattern.search(line) for pattern in patterns)
    ]


def check(root: Path, paths: Sequence[str], record: Sequence[str]) -> list[Finding]:
    recorded, findings = parse_record(record)
    for path in paths:
        if path.startswith(GENERATED):
            continue
        text = (root / path).read_text(encoding="utf-8", errors="replace")
        lines = suppression_lines(path, text)
        allowed = recorded.get(path, 0)
        if len(lines) > allowed:
            noun = "suppression" if len(lines) == 1 else "suppressions"
            message = (
                f"{len(lines)} {noun}, {allowed} recorded. A suppression hides a finding"
                " from a check. Fix the finding, or ask the maintainer to record the"
                f" suppression with its reason in {RECORD}"
            )
            findings.append(Finding(path, lines[allowed], message))
    return findings


def main() -> int:
    try:
        root, paths = working_copy()
    except ConfigurationError as error:
        print(f"suppression ratchet cannot run: {error}", file=sys.stderr)
        return 2
    record_file = root / RECORD
    record = record_file.read_text(encoding="utf-8").splitlines() if record_file.is_file() else []
    findings = check(root, paths, record)
    for finding in findings:
        print(finding.render(), file=sys.stderr)
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
