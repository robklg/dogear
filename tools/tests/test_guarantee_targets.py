# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests for what `make test-contract` and `make test-flows` say when a test fails.

Goal: a session that sees a test with a guarantee fail reads what to do
next to the failure.
"""

from __future__ import annotations

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from tools.agent_guard import ADVICE

REPOSITORY_ROOT = Path(__file__).resolve().parent.parent.parent
# Stands in for a test runner: it ends with the status that the test names.
TEST_RUNNER = '#!/bin/sh\nexit "${RUNNER_STATUS:-0}"\n'
CONTAINERS = "#!/bin/sh\nexit 0\n"


class GuaranteeTargets(unittest.TestCase):
    directory: Path

    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)
        for name, script in (("uv", TEST_RUNNER), ("npm", TEST_RUNNER), ("docker", CONTAINERS)):
            command = self.directory / "bin" / name
            command.parent.mkdir(exist_ok=True)
            _ = command.write_text(script, encoding="utf-8")
            command.chmod(0o755)

    def make(self, target: str, status: int, *options: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["make", "--file", str(REPOSITORY_ROOT / "Makefile"), target, *options],
            cwd=self.directory,
            env={
                "PATH": f"{self.directory / 'bin'}{os.pathsep}{os.environ['PATH']}",
                "RUNNER_STATUS": str(status),
            },
            capture_output=True,
            encoding="utf-8",
            check=False,
        )

    def test_a_failing_test_gives_the_advice_of_the_stop_hook(self) -> None:
        for target, test in (("test-contract", "contract test"), ("test-flows", "flow test")):
            for options in ((), ("REPORT=report",)):
                with self.subTest(target=target, options=options):
                    result = self.make(target, 3, *options)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn("Error 3", result.stderr)
                    self.assertIn(f"A {test} fails. {ADVICE}\n", result.stdout)

    def test_passing_tests_say_nothing(self) -> None:
        for target in ("test-contract", "test-flows"):
            for options in ((), ("REPORT=report",)):
                with self.subTest(target=target, options=options):
                    result = self.make(target, 0, *options)
                    self.assertEqual(result.returncode, 0)
                    self.assertNotIn(ADVICE, result.stdout)


if __name__ == "__main__":
    _ = unittest.main()
