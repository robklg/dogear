# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests for the guard on shell commands of an agent session."""

from __future__ import annotations

import subprocess
import tempfile
import unittest
from pathlib import Path

from tools.agent_guard import (
    ask_rules,
    decide,
    decision_on,
    has_changes,
    parse_json,
    protected_patterns,
)

RULES = [
    "Edit(/Makefile)",
    "Edit(/tools/**)",
    "Edit(**/CLAUDE.md)",
    "Edit(**/pyproject.toml)",
    "Edit(/web/eslint.config.js)",
    "Edit(/web/package.json)",
    "Bash(git push *)",
]
PATTERNS = protected_patterns(RULES)
# Assembled at run time, so that this file can be committed through the hooks.
NO_VERIFY = "--no-" + "verify"
HOOKS_PATH = "core." + "hooksPath"
# Claude Code runs a command in the root of the repository, and so does this test.
ROOT = Path.cwd().as_posix()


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
            "git commit --no-edit --amend",
            "git log --no-walk -n 3",
        ):
            with self.subTest(command=command):
                self.assertEqual(self.decision(command), "allow")

    def test_command_that_reads_the_hooks_path_passes(self) -> None:
        for command in (
            f"git config --get {HOOKS_PATH}",
            f"git config {HOOKS_PATH}",
            f"git config get {HOOKS_PATH}",
            f'git config --default "" --get {HOOKS_PATH}',
            f"git config --local --get {HOOKS_PATH.lower()}",
            f"git config --show-origin {HOOKS_PATH}",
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
            f"git config unset {HOOKS_PATH}",
            f"git config set {HOOKS_PATH} .git/hooks",
            f"git config --get {HOOKS_PATH} && git config {HOOKS_PATH} /dev/null",
            # Git reads the name of a setting in any letter case.
            f"git -c {HOOKS_PATH.lower()}=/dev/null commit -m 'fix: x'",
            f"git -c {HOOKS_PATH.upper()}=/dev/null commit -m 'fix: x'",
            f"git config {HOOKS_PATH.lower()} .git/hooks",
            # Git reads the start of a long option as the option.
            f"git commit {NO_VERIFY[:-1]} -m 'fix: x'",
            f"git commit {NO_VERIFY[:-2]} -m 'fix: x'",
            f"git push {NO_VERIFY[:-3]}",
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
            # A path is read from the directory that the command moved to.
            "cd tools && echo x > agent_guard.py",
            "cd tools; rm doctor.py",
            "cd ./tools/githooks && chmod -x commit-msg",
            "cd web && cd ../tools && echo x >> doctor.py",
            "cd server/domain && sed -i '' 's/a/b/' pyproject.toml",
            "(cd tools && touch new_tool.py)",
            f"cd {ROOT}/tools && echo x > doctor.py",
            f"echo x > {ROOT}/Makefile",
            "cd web 2>/dev/null && echo x > eslint.config.js",
            "cd -- web && echo x > eslint.config.js",
            "cd -P web && rm package.json",
            "pushd web && echo x > eslint.config.js",
            "pushd web > /dev/null; rm package.json; popd",
            "cd web && echo x >| eslint.config.js",
            "echo x >| Makefile",
            "make lint &> Makefile",
            "git -C web checkout -- eslint.config.js",
            "git -C web restore package.json",
            f"git -C {ROOT}/web restore package.json",
            "cd web && git -C .. checkout -- Makefile",
        ):
            with self.subTest(command=command):
                self.assertEqual(self.decision(command), "ask")

    def test_shell_write_to_an_open_path_passes(self) -> None:
        for command in (
            "rm web/src/components/Old.tsx",
            "echo x > notes.txt",
            "sed -i '' 's/a/b/' README.md",
            "cd web && echo x > notes.txt",
            "cd web/src && rm components/Old.tsx",
            "cd tools && cd .. && echo x > notes.txt",
            f"cd {ROOT}/web && echo x > notes.txt",
            "cd /tmp && echo x > notes.txt",
            "cd web 2>/dev/null && echo x > notes.txt",
            "make lint 2>&1 | tail -n 3",
            "git -C web status --short",
            "git -C web restore src/main.tsx",
        ):
            with self.subTest(command=command):
                self.assertEqual(self.decision(command), "allow")

    def test_command_starts_in_the_directory_that_the_session_is_in(self) -> None:
        for command, directory, action in (
            ("echo x > eslint.config.js", f"{ROOT}/web", "ask"),
            ("rm package.json", f"{ROOT}/web", "ask"),
            ("cd .. && echo x > web/eslint.config.js", f"{ROOT}/web/src", "ask"),
            ("echo x > doctor.py", f"{ROOT}/tools", "ask"),
            ("echo x > notes.txt", f"{ROOT}/web", "allow"),
            ("echo x > eslint.config.js", ROOT, "allow"),
            ("echo x > eslint.config.js", "/elsewhere", "allow"),
        ):
            with self.subTest(command=command, directory=directory):
                self.assertEqual(decide(command, PATTERNS, directory).action, action)

    def test_hook_reads_the_directory_of_the_session_from_the_event(self) -> None:
        settings = Path(".claude") / "settings.json"
        committed = subprocess.run(
            ["git", "show", f"HEAD:{settings.as_posix()}"],
            check=True,
            capture_output=True,
            encoding="utf-8",
        ).stdout
        self.assertIn("Edit(/web/eslint.config.js)", ask_rules(parse_json(committed)))
        patterns = protected_patterns(ask_rules(parse_json(committed)))
        for directory, action in ((f"{ROOT}/web", "ask"), (ROOT, "allow")):
            event = {"tool_input": {"command": "echo x > eslint.config.js"}, "cwd": directory}
            with self.subTest(directory=directory):
                self.assertEqual(decision_on(event, patterns).action, action)
        self.assertEqual(decision_on({"tool_input": {}, "cwd": ROOT}, patterns).action, "allow")

    def test_removal_of_the_section_of_the_hooks_path_is_denied(self) -> None:
        for command in (
            "git config --remove-section core",
            "git config --rename-section core other",
            "git config remove-section core",
            "git config --local --remove-section CORE",
        ):
            with self.subTest(command=command):
                self.assertEqual(self.decision(command), "deny")
        for command in (
            "git config --remove-section branch.old",
            "git config --rename-section branch.old branch.new",
        ):
            with self.subTest(command=command):
                self.assertEqual(self.decision(command), "allow")

    def test_decision_states_its_reason(self) -> None:
        self.assertIn("git hooks", decide(f"git commit {NO_VERIFY}", PATTERNS).reason)
        self.assertIn("Makefile", decide("rm Makefile", PATTERNS).reason)


class ChangedWorkingCopy(unittest.TestCase):
    """What the Stop hook reads to decide whether the checks run."""

    directory: Path

    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)

    def start_repository(self) -> None:
        _ = subprocess.run(
            ["git", "init", "--quiet"], cwd=self.directory, check=True, capture_output=True
        )

    def test_a_working_copy_as_it_was_committed_has_no_change(self) -> None:
        self.start_repository()
        self.assertFalse(has_changes(self.directory))

    def test_a_file_that_git_does_not_track_yet_is_a_change(self) -> None:
        self.start_repository()
        _ = (self.directory / "new.py").write_text("", encoding="utf-8")
        self.assertTrue(has_changes(self.directory))

    def test_a_status_that_git_cannot_give_counts_as_a_change(self) -> None:
        self.assertTrue(has_changes(self.directory))


if __name__ == "__main__":
    _ = unittest.main()
