# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests that the git hooks refuse a merge commit, so that the history stays linear."""

from __future__ import annotations

import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from typing import final

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
ADVICE = "git merge --ff-only"


@final
class MergeRefusal(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        # A git hook that runs these tests sets GIT_ variables for its own repository.
        self.environment = {
            name: value for name, value in os.environ.items() if not name.startswith("GIT_")
        } | {
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_AUTHOR_NAME": "Example",
            "GIT_AUTHOR_EMAIL": "author@example.com",
            "GIT_COMMITTER_NAME": "Example",
            "GIT_COMMITTER_EMAIL": "author@example.com",
            "PYTHONPATH": str(REPOSITORY_ROOT),
        }
        _ = self.git("init", "--quiet", "--initial-branch=main")
        self.commit("base.txt", "base")
        _ = self.git("config", "core.hooksPath", str(REPOSITORY_ROOT / "tools" / "githooks"))

    def git(self, *arguments: str, check: bool = True) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["git", *arguments],
            cwd=self.root,
            env=self.environment,
            capture_output=True,
            text=True,
            check=check,
        )

    def commit(self, name: str, content: str) -> None:
        _ = (self.root / name).write_text(f"{content}\n", encoding="utf-8")
        _ = self.git("add", name)
        _ = self.git("commit", "--quiet", "--message", f"test: {content}")

    def branch_with_commit(self, name: str, content: str) -> None:
        _ = self.git("switch", "--quiet", "--create", "side")
        self.commit(name, content)
        _ = self.git("switch", "--quiet", "main")

    def assert_refused(self, result: subprocess.CompletedProcess[str]) -> None:
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(ADVICE, result.stderr)
        self.assertEqual(self.git("rev-list", "--merges", "--count", "HEAD").stdout.strip(), "0")

    def test_a_merge_commit_is_refused(self) -> None:
        self.branch_with_commit("side.txt", "side")
        self.assert_refused(self.git("merge", "--no-ff", "--no-edit", "side", check=False))

    def test_the_commit_of_a_merge_with_conflicts_is_refused(self) -> None:
        self.branch_with_commit("base.txt", "side")
        self.commit("base.txt", "main")
        _ = self.git("merge", "side", check=False)
        _ = self.git("add", "base.txt")
        self.assert_refused(self.git("commit", "--no-edit", check=False))

    def test_a_fast_forward_merge_passes(self) -> None:
        self.branch_with_commit("side.txt", "side")
        _ = self.git("merge", "--quiet", "--ff-only", "side")
        self.assertTrue((self.root / "side.txt").exists())
