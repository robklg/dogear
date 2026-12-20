# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests for the ratchet on suppression comments."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from tools.suppression_ratchet import check

# Suppression comments are assembled at run time, so that the ratchet does not
# count these examples.
HASH = "#"
TYPE_IGNORE = f"{HASH} type: ignore[arg-type]"
PYRIGHT_IGNORE = f"{HASH} pyright: ignore[reportAny]"
PYRIGHT_FILE_RULE = f"{HASH} pyright: reportAny=false"
NOQA = f"{HASH} noqa: S101"
TS_IGNORE = "// @" + "ts-ignore"
TS_EXPECT_ERROR = "// @" + "ts-expect-error"
ESLINT_DISABLE = "// eslint-" + "disable-next-line no-console"
MIGRATION = "server/adapters/src/dogear_adapters/postgres/migrations/versions/0002_change.py"
SQUAWK_IGNORE = "-- squawk-" + "ignore ban-drop-column"
SQUAWK_IGNORE_FILE = "-- squawk-" + "ignore-file"
LINT_IGNORE = "-- migration-lint-" + "ignore"


class Ratchet(unittest.TestCase):
    root: Path

    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def write(self, name: str, content: str) -> None:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        _ = path.write_text(content, encoding="utf-8")

    def findings(self, allowed: str = "") -> list[str]:
        paths = sorted(
            path.relative_to(self.root).as_posix()
            for path in self.root.rglob("*")
            if path.is_file()
        )
        return [finding.render() for finding in check(self.root, paths, allowed.splitlines())]

    def test_code_without_suppressions_passes(self) -> None:
        self.write("server/a.py", "x: int = 1  # the first value\n")
        self.assertEqual(self.findings(), [])

    def test_every_kind_of_python_suppression_is_found(self) -> None:
        for comment in (TYPE_IGNORE, PYRIGHT_IGNORE, PYRIGHT_FILE_RULE, NOQA):
            with self.subTest(comment=comment):
                self.write("server/a.py", f"x: int = 1  {comment}\n")
                findings = self.findings()
                self.assertEqual(len(findings), 1, findings)
                self.assertIn("server/a.py:1: 1 suppression, 0 recorded", findings[0])

    def test_every_kind_of_typescript_suppression_is_found(self) -> None:
        for comment in (TS_IGNORE, TS_EXPECT_ERROR, ESLINT_DISABLE):
            with self.subTest(comment=comment):
                self.write("web/src/a.ts", f"{comment}\nconst x = 1;\n")
                self.assertEqual(len(self.findings()), 1)

    def test_recorded_suppression_passes(self) -> None:
        self.write("server/a.py", f"x: int = 1  {TYPE_IGNORE}\n")
        self.assertEqual(self.findings("server/a.py 1 the library publishes no types\n"), [])

    def test_suppression_beyond_the_recorded_count_is_rejected(self) -> None:
        self.write("server/a.py", f"x: int = 1  {TYPE_IGNORE}\ny: int = 2  {NOQA}\n")
        findings = self.findings("# a comment\n\nserver/a.py 1 the library publishes no types\n")
        self.assertEqual(len(findings), 1, findings)
        self.assertIn("server/a.py:2: 2 suppressions, 1 recorded", findings[0])

    def test_record_without_a_reason_is_rejected(self) -> None:
        self.write("server/a.py", f"x: int = 1  {TYPE_IGNORE}\n")
        findings = self.findings("server/a.py 1\n")
        self.assertTrue(any("needs a path, a count and a reason" in f for f in findings), findings)

    def test_a_statement_that_a_migration_hides_from_the_lint_is_a_suppression(self) -> None:
        for comment in (SQUAWK_IGNORE, SQUAWK_IGNORE_FILE, LINT_IGNORE):
            with self.subTest(comment=comment):
                self.write(MIGRATION, f'def upgrade() -> None:\n    op.execute("{comment}")\n')
                findings = self.findings()
                self.assertEqual(len(findings), 1, findings)
                self.assertIn(f"{MIGRATION}:2: 1 suppression, 0 recorded", findings[0])

    def test_recorded_step_of_a_migration_passes(self) -> None:
        self.write(MIGRATION, f'op.execute("{LINT_IGNORE}")\nop.execute("{SQUAWK_IGNORE}")\n')
        self.assertEqual(self.findings(f"{MIGRATION} 2 the sign-ins end with this release\n"), [])

    def test_the_comment_of_a_migration_counts_in_a_migration_only(self) -> None:
        self.write("tools/lint.py", f'ADVICE = "{LINT_IGNORE} or {SQUAWK_IGNORE}"\n')
        self.assertEqual(self.findings(), [])

    def test_generated_code_is_not_counted(self) -> None:
        self.write("server/api/src/dogear_api/server/x.py", f"x = 1  {TYPE_IGNORE}\n")
        self.assertEqual(self.findings(), [])


if __name__ == "__main__":
    _ = unittest.main()
