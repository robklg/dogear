# SPDX-License-Identifier: GPL-3.0-or-later
"""The files of the repository hold no personal detail that a committed pattern knows.

The git hooks read what a commit adds. This test reads every file that git
tracks, whole, by the patterns as they are now. Its marker is the one that
pytest reads, so this file needs pytest; the tests of each tool stand in
files of their own and run on a bare Python.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from tools import privacy_check
from tools.privacy_check import GENERIC_RULES, Finding


@pytest.mark.requirement("PRIV-001")
def test_no_tracked_file_holds_a_personal_detail_in_its_text_or_its_name() -> None:
    root = Path(privacy_check.git("rev-parse", "--show-toplevel").strip())
    tracked = privacy_check.git("-C", str(root), "ls-files", "-z").split("\0")
    findings: list[Finding] = []
    for path in filter(None, tracked):
        file = root / path
        if file.is_file():
            lines = file.read_text(encoding="utf-8", errors="replace").split("\n")
            rules = privacy_check.rules_for_path(path, GENERIC_RULES, [])
            findings.extend(privacy_check.scan_lines(path, enumerate(lines, start=1), rules))
        findings.extend(privacy_check.scan_added_name(f"{path} (file name)", path))

    assert [finding.render() for finding in findings] == []
