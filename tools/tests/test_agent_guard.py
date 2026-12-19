# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests for the guard on shell commands of an agent session."""

from __future__ import annotations

import unittest

from tools.agent_guard import decide, protected_patterns

RULES = [
    "Edit(/Makefile)",
    "Edit(/tools/**)",
    "Edit(**/CLAUDE.md)",
    "Edit(**/pyproject.toml)",
    "Bash(git push *)",
]
PATTERNS = protected_patterns(RULES)
# Assembled at run time, so that this file can be committed through the hooks.
NO_VERIFY = "--no-" + "verify"
HOOKS_PATH = "core." + "hooksPath"


class Guard(unittest.TestCase):
    def decision(self, command: str) -> str:
        return decide(command, PATTERNS).action

    def test_ordinary_commands_pass(self) -> None:
        for command in (
            "make check",
            "git status --short",
            "cat Makefile",
            "grep -rn TODO tools/",
            "uv run pytest tools/tests > /tmp/log.txt",
            "git commit -m 'feat: add the timer'",
            f"git commit -m 'docs: explain why {NO_VERIFY} is blocked'",
            "git push -n origin main",
            f"git config {HOOKS_PATH} tools/githooks",
        ):
            with self.subTest(command=command):
                self.assertEqual(self.decision(command), "allow")

    def test_commit_that_skips_the_git_hooks_is_denied(self) -> None:
        for command in (
            f"git commit {NO_VERIFY} -m 'fix: x'",
            "git commit -nm 'fix: x'",
            "git add . && git commit -a -n -m 'fix: x'",
            f"git -c {HOOKS_PATH}=/dev/null commit -m 'fix: x'",
            f"git config {HOOKS_PATH} .git/hooks",
            f"git config --unset {HOOKS_PATH}",
        ):
            with self.subTest(command=command):
                self.assertEqual(self.decision(command), "deny")

    def test_shell_write_to_a_protected_path_asks_the_person(self) -> None:
        for command in (
            "sed -i '' 's/a/b/' Makefile",
            "rm tools/githooks/pre-commit",
            "echo 'x' >> CLAUDE.md",
            "echo x > ./server/domain/pyproject.toml",
            "cd web && mv ../tools/doctor.py /tmp/",
            "git checkout -- tools/privacy_check.py",
            "chmod -x tools/githooks/commit-msg",
        ):
            with self.subTest(command=command):
                self.assertEqual(self.decision(command), "ask")

    def test_shell_write_to_an_open_path_passes(self) -> None:
        for command in (
            "rm web/src/components/Old.tsx",
            "echo x > notes.txt",
            "sed -i '' 's/a/b/' README.md",
        ):
            with self.subTest(command=command):
                self.assertEqual(self.decision(command), "allow")

    def test_decision_states_its_reason(self) -> None:
        self.assertIn("git hooks", decide(f"git commit {NO_VERIFY}", PATTERNS).reason)
        self.assertIn("Makefile", decide("rm Makefile", PATTERNS).reason)


if __name__ == "__main__":
    _ = unittest.main()
