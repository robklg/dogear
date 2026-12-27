# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests for the guard on the edits and the shell commands of an agent session."""

from __future__ import annotations

import contextlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools import agent_guard
from tools.agent_guard import (
    ADVICE,
    PROTECTED_PATHS,
    Group,
    before_stop,
    decide,
    decision_on,
    groups_of,
    has_changes,
    is_json_array,
    main,
    mark,
    member,
    note_on_edit,
    parse_json,
    record_of,
    state_of,
)

SAFEGUARD = "A safeguard of the repository."
CONFIGURATION = "The configuration of a check."
GROUPS = [
    Group(
        ("/Makefile", "/tools/**", "/.claude/**", "**/CLAUDE.md", "**/pyproject.toml"), SAFEGUARD
    ),
    Group(("/web/eslint.config.js", "/web/package.json"), CONFIGURATION),
]
SETTINGS = Path(".claude") / "settings.json"
# Assembled at run time, so that this file can be committed through the hooks.
NO_VERIFY = "--no-" + "verify"
HOOKS_PATH = "core." + "hooksPath"
# Claude Code runs a command in the root of the repository, and so does this test.
ROOT = Path.cwd().as_posix()
# Where Claude Code keeps the worktree of a session.
WORKTREE = f"{ROOT}/.claude/worktrees/trial"


class Guard(unittest.TestCase):
    def decision(self, command: str) -> str:
        return decide(command, GROUPS).action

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

    def test_shell_write_to_a_protected_path_gets_a_note(self) -> None:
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
                self.assertEqual(self.decision(command), "note")

    def test_the_note_is_that_of_the_group_of_the_path(self) -> None:
        for command, note in (
            ("rm Makefile", SAFEGUARD),
            ("cd web && rm package.json", CONFIGURATION),
            ("rm notes.txt; echo x > web/eslint.config.js; rm Makefile", CONFIGURATION),
        ):
            with self.subTest(command=command):
                self.assertIn(note, decide(command, GROUPS).reason)

    def test_a_denial_wins_over_a_note(self) -> None:
        for command in (
            f"rm Makefile && git commit {NO_VERIFY} -m 'fix: x'",
            f"git commit {NO_VERIFY} -m 'fix: x' && rm Makefile",
            f"git -c {HOOKS_PATH}=/dev/null checkout -- Makefile",
        ):
            with self.subTest(command=command):
                self.assertEqual(self.decision(command), "deny")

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
            ("echo x > eslint.config.js", f"{ROOT}/web", "note"),
            ("rm package.json", f"{ROOT}/web", "note"),
            ("cd .. && echo x > web/eslint.config.js", f"{ROOT}/web/src", "note"),
            ("echo x > doctor.py", f"{ROOT}/tools", "note"),
            ("echo x > notes.txt", f"{ROOT}/web", "allow"),
            ("echo x > eslint.config.js", ROOT, "allow"),
            ("echo x > eslint.config.js", "/elsewhere", "allow"),
        ):
            with self.subTest(command=command, directory=directory):
                self.assertEqual(decide(command, GROUPS, directory).action, action)

    def test_a_command_in_the_worktree_of_a_session_is_read_from_the_root_of_that_worktree(
        self,
    ) -> None:
        for command, directory, action in (
            ("echo x > notes.txt", WORKTREE, "allow"),
            ("rm src/components/Old.tsx", f"{WORKTREE}/web", "allow"),
            (f"echo x > {WORKTREE}/web/notes.txt", ROOT, "allow"),
            (
                "git worktree remove .claude/worktrees/trial && rm -rf .claude/worktrees/trial",
                ROOT,
                "allow",
            ),
            ("echo x > eslint.config.js", f"{WORKTREE}/web", "note"),
            ("cd web && rm package.json", WORKTREE, "note"),
            (f"echo x > {WORKTREE}/Makefile", ROOT, "note"),
            ("echo x > .claude/settings.json", WORKTREE, "note"),
            ("echo x > .claude/settings.json", ROOT, "note"),
        ):
            with self.subTest(command=command, directory=directory):
                self.assertEqual(decide(command, GROUPS, directory).action, action)

    def test_hook_reads_the_directory_of_the_session_from_the_event(self) -> None:
        groups = groups_of(PROTECTED_PATHS.read_text(encoding="utf-8"))
        self.assertIn("/web/eslint.config.js", [path for group in groups for path in group.paths])
        for directory, action in ((f"{ROOT}/web", "note"), (ROOT, "allow")):
            event = {"tool_input": {"command": "echo x > eslint.config.js"}, "cwd": directory}
            with self.subTest(directory=directory):
                self.assertEqual(decision_on(event, groups).action, action)
        self.assertEqual(decision_on({"tool_input": {}, "cwd": ROOT}, groups).action, "allow")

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
        self.assertIn("git hooks", decide(f"git commit {NO_VERIFY}", GROUPS).reason)
        self.assertIn("Makefile", decide("rm Makefile", GROUPS).reason)


class Edits(unittest.TestCase):
    """What the hook before an edit says about the file of the edit."""

    def note(self, file_path: str, directory: str = ROOT) -> str | None:
        event = {"tool_input": {"file_path": file_path}, "cwd": directory}
        return note_on_edit(event, GROUPS)

    def test_an_edit_of_a_protected_path_gets_the_note_of_its_group(self) -> None:
        for path, note in (
            ("Makefile", SAFEGUARD),
            ("tools/tests/test_new.py", SAFEGUARD),
            ("server/api/pyproject.toml", SAFEGUARD),
            ("web/CLAUDE.md", SAFEGUARD),
            ("web/eslint.config.js", CONFIGURATION),
            ("web/package.json", CONFIGURATION),
        ):
            with self.subTest(path=path):
                self.assertEqual(self.note(f"{ROOT}/{path}"), f"{path} is a protected path. {note}")

    def test_an_edit_of_another_path_gets_no_note(self) -> None:
        for file_path in (
            f"{ROOT}/web/src/logic/books.ts",
            f"{ROOT}/web/Makefile",
            f"{ROOT}/../Makefile",
            "/elsewhere/Makefile",
            "/elsewhere/pyproject.toml",
        ):
            with self.subTest(file_path=file_path):
                self.assertIsNone(self.note(file_path))

    def test_an_event_without_a_file_path_gets_no_note(self) -> None:
        for text in ("{}", '{"tool_input": {}}', '{"tool_input": {"file_path": 3}}'):
            with self.subTest(event=text):
                self.assertIsNone(note_on_edit(parse_json(text), GROUPS))

    def test_a_path_in_the_worktree_of_a_session_is_read_from_the_root_of_that_worktree(
        self,
    ) -> None:
        for file_path, directory, note in (
            (f"{WORKTREE}/web/src/logic/books.ts", ROOT, None),
            ("src/logic/books.ts", f"{WORKTREE}/web", None),
            (f"{WORKTREE}/web/eslint.config.js", ROOT, CONFIGURATION),
            ("eslint.config.js", f"{WORKTREE}/web", CONFIGURATION),
            (f"{WORKTREE}/Makefile", WORKTREE, SAFEGUARD),
            (f"{WORKTREE}/.claude/settings.json", WORKTREE, SAFEGUARD),
        ):
            with self.subTest(file_path=file_path, directory=directory):
                found = self.note(file_path, directory)
                self.assertEqual(found is None, note is None)
                self.assertIn(note or "", found or "")

    def test_a_path_is_read_from_the_directory_of_the_session(self) -> None:
        for file_path, directory, noted in (
            ("eslint.config.js", f"{ROOT}/web", True),
            ("../Makefile", f"{ROOT}/web", True),
            ("web/eslint.config.js", ROOT, True),
            ("eslint.config.js", ROOT, False),
            ("eslint.config.js", "/elsewhere", False),
        ):
            with self.subTest(file_path=file_path, directory=directory):
                self.assertEqual(self.note(file_path, directory) is not None, noted)


class ListOfProtectedPaths(unittest.TestCase):
    def test_a_list_holds_groups_of_paths_with_a_note(self) -> None:
        text = json.dumps(
            {
                "groups": [
                    {"paths": ["/Makefile", "/tools/**"], "note": SAFEGUARD},
                    {"paths": ["/web/package.json"], "note": CONFIGURATION},
                ]
            }
        )
        self.assertEqual(
            groups_of(text),
            [
                Group(("/Makefile", "/tools/**"), SAFEGUARD),
                Group(("/web/package.json",), CONFIGURATION),
            ],
        )

    def test_what_is_no_group_is_left_out(self) -> None:
        for text in ("{}", "[]", '{"groups": 3}', '{"groups": [3, {"paths": ["/Makefile"]}]}'):
            with self.subTest(text=text):
                self.assertEqual(groups_of(text), [])

    def test_the_list_of_the_repository_has_paths_and_a_note_in_each_group(self) -> None:
        text = PROTECTED_PATHS.read_text(encoding="utf-8")
        listed = member(parse_json(text), "groups")
        assert is_json_array(listed)
        groups = groups_of(text)
        self.assertGreater(len(groups), 0)
        self.assertEqual(len(groups), len(listed))
        for group in groups:
            with self.subTest(note=group.note):
                self.assertGreater(len(group.paths), 0)
                self.assertTrue(group.note.strip())
        self.assertIsNotNone(
            note_on_edit({"tool_input": {"file_path": "web/flows/app.ts"}}, groups)
        )

    def test_no_edit_of_the_repository_prompts_the_person(self) -> None:
        settings = parse_json(SETTINGS.read_text(encoding="utf-8"))
        asked = member(member(settings, "permissions"), "ask")
        rules = asked if is_json_array(asked) else []
        self.assertEqual([rule for rule in rules if str(rule).startswith("Edit(")], [])


class Hooks(unittest.TestCase):
    """The module as Claude Code runs it, in the root of the repository."""

    def run_hook(self, name: str, event: object) -> tuple[int, object]:
        """Return the exit status of a hook and what it printed: None when that is nothing."""
        printed = io.StringIO()
        event_text = io.StringIO(json.dumps(event))
        with patch("sys.stdin", event_text), contextlib.redirect_stdout(printed):
            status = main([name])
        return status, parse_json(printed.getvalue() or "null")

    def test_an_edit_of_a_protected_path_gets_a_note_and_no_decision(self) -> None:
        for file_path in (f"{ROOT}/web/flows/app.ts", f"{ROOT}/Makefile"):
            with self.subTest(file_path=file_path):
                event = {"tool_name": "Edit", "tool_input": {"file_path": file_path}, "cwd": ROOT}
                status, printed = self.run_hook("edit", event)
                output = member(printed, "hookSpecificOutput")
                self.assertEqual(status, 0)
                self.assertEqual(member(output, "hookEventName"), "PreToolUse")
                self.assertIn("is a protected path", str(member(output, "additionalContext")))
                self.assertIsNone(member(output, "permissionDecision"))

    def test_an_edit_of_another_path_prints_nothing(self) -> None:
        for file_path in (f"{ROOT}/web/src/logic/books.ts", "/elsewhere/Makefile"):
            with self.subTest(file_path=file_path):
                event = {"tool_name": "Write", "tool_input": {"file_path": file_path}, "cwd": ROOT}
                self.assertEqual(self.run_hook("edit", event), (0, None))
        self.assertEqual(self.run_hook("edit", {}), (0, None))

    def test_a_shell_write_to_a_protected_path_gets_a_note_and_no_decision(self) -> None:
        event = {"tool_input": {"command": "echo x >> Makefile"}, "cwd": ROOT}
        status, printed = self.run_hook("bash", event)
        output = member(printed, "hookSpecificOutput")
        self.assertEqual(status, 0)
        self.assertIn("Makefile, a protected path", str(member(output, "additionalContext")))
        self.assertIsNone(member(output, "permissionDecision"))

    def test_a_command_that_skips_the_git_hooks_is_denied_with_its_reason(self) -> None:
        event = {"tool_input": {"command": f"rm Makefile && git commit {NO_VERIFY}"}, "cwd": ROOT}
        status, printed = self.run_hook("bash", event)
        output = member(printed, "hookSpecificOutput")
        self.assertEqual(status, 0)
        self.assertEqual(member(output, "permissionDecision"), "deny")
        self.assertIn("git hooks", str(member(output, "permissionDecisionReason")))
        self.assertIsNone(member(output, "additionalContext"))

    def test_a_list_that_is_missing_or_is_no_json_protects_nothing_and_fails_no_edit(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        missing = Path(directory.name) / "missing.json"
        broken = Path(directory.name) / "broken.json"
        _ = broken.write_text("{", encoding="utf-8")
        edit = {"tool_input": {"file_path": f"{ROOT}/Makefile"}, "cwd": ROOT}
        shell = {"tool_input": {"command": "rm Makefile"}, "cwd": ROOT}
        for file in (missing, broken):
            with self.subTest(file=file.name), patch.object(agent_guard, "PROTECTED_PATHS", file):
                self.assertEqual(self.run_hook("edit", edit), (0, None))
                self.assertEqual(self.run_hook("bash", shell), (0, None))

    def test_the_settings_run_the_guard_before_an_edit_and_before_a_shell_command(self) -> None:
        settings = parse_json(SETTINGS.read_text(encoding="utf-8"))
        entries = member(member(settings, "hooks"), "PreToolUse")
        assert is_json_array(entries)
        run = {
            str(member(entry, "matcher")): json.dumps(member(entry, "hooks")) for entry in entries
        }
        self.assertIn("tools.agent_guard edit", run.get("Edit|Write", ""))
        self.assertIn("tools.agent_guard bash", run.get("Bash", ""))


class FailingChecks(unittest.TestCase):
    """What the Stop hook says when the fast checks fail."""

    def stop(self, status_of_checks: int) -> tuple[int, str]:
        def run(command: list[str], **_options: object) -> subprocess.CompletedProcess[str]:
            if command[0] == "git":
                return subprocess.CompletedProcess(command, 0, " M tools/doctor.py\n", "")
            if command[0] == "make":
                return subprocess.CompletedProcess(command, status_of_checks, "the failure\n", "")
            return subprocess.CompletedProcess(command, 0, "", "")

        said = io.StringIO()
        # A record of its own, so that the test neither reads nor writes that of the working copy.
        with (
            tempfile.TemporaryDirectory() as memory,
            patch.object(subprocess, "run", run),
            contextlib.redirect_stderr(said),
        ):
            status = before_stop({}, Path(memory))
        return status, said.getvalue()

    def test_failing_checks_keep_the_session_going_with_the_advice_and_the_failure(self) -> None:
        status, said = self.stop(2)
        self.assertEqual(status, 2)
        self.assertIn(f"`make check-fast` fails. {ADVICE}", said)
        self.assertIn("the failure", said)

    def test_passing_checks_say_nothing(self) -> None:
        self.assertEqual(self.stop(0), (0, ""))

    def test_the_advice_names_the_code_the_person_and_the_skill(self) -> None:
        for part in ("Change the code", "report to the person", "requirement skill"):
            with self.subTest(part=part):
                self.assertIn(part, ADVICE)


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

    def test_a_working_copy_that_stays_as_it_is_keeps_its_state(self) -> None:
        self.start_repository()
        _ = (self.directory / "new.py").write_text("a", encoding="utf-8")
        self.assertEqual(state_of(self.directory), state_of(self.directory))

    def test_an_edit_of_a_changed_file_is_another_state(self) -> None:
        self.start_repository()
        _ = (self.directory / "new.py").write_text("a", encoding="utf-8")
        before = state_of(self.directory)
        _ = (self.directory / "new.py").write_text("ab", encoding="utf-8")
        self.assertNotEqual(before, state_of(self.directory))

    def test_a_status_that_git_cannot_give_is_no_state(self) -> None:
        self.assertIsNone(state_of(self.directory))


CHANGED = " M tools/doctor.py\0"
CHANGED_AGAIN = " M tools/files.py\0"


class RememberedChecks(unittest.TestCase):
    """What the Stop hook leaves out: a state of the working copy whose fast checks ran or run."""

    memory: Path
    runs: int

    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.memory = Path(directory.name)
        self.runs = 0

    def git_says(self, changed: str) -> contextlib.AbstractContextManager[object]:
        def run(command: list[str], **_options: object) -> subprocess.CompletedProcess[str]:
            return subprocess.CompletedProcess(command, 0, changed, "")

        return patch.object(subprocess, "run", run)

    def stop(self, status_of_checks: int = 0, changed: str = CHANGED) -> int:
        def run(command: list[str], **_options: object) -> subprocess.CompletedProcess[str]:
            if command[0] == "git":
                return subprocess.CompletedProcess(command, 0, changed, "")
            if command[0] == "make":
                self.runs += 1
                return subprocess.CompletedProcess(command, status_of_checks, "the failure\n", "")
            return subprocess.CompletedProcess(command, 0, "", "")

        with patch.object(subprocess, "run", run), contextlib.redirect_stderr(io.StringIO()):
            return before_stop({}, self.memory)

    def mark(self, outcome: str, changed: str = CHANGED) -> None:
        """As `make check-fast` does at its start and its end."""
        with self.git_says(changed):
            mark(outcome, self.memory)

    def test_a_state_that_passed_is_not_checked_again(self) -> None:
        _ = self.stop()
        self.assertEqual(self.stop(), 0)
        self.assertEqual(self.runs, 1)

    def test_another_state_is_checked_again(self) -> None:
        _ = self.stop()
        _ = self.stop(changed=CHANGED_AGAIN)
        self.assertEqual(self.runs, 2)

    def test_a_state_that_failed_is_checked_again(self) -> None:
        _ = self.stop(2)
        self.assertEqual(self.stop(2), 2)
        self.assertEqual(self.runs, 2)

    def test_a_state_whose_checks_did_not_end_is_not_checked_again(self) -> None:
        # A run that still goes on, such as `make check`, or one that was interrupted.
        self.mark("started")
        self.assertEqual(self.stop(), 0)
        self.assertEqual(self.runs, 0)

    def test_a_state_that_passed_outside_the_hook_is_not_checked(self) -> None:
        self.mark("started")
        self.mark("passed")
        self.assertEqual(self.stop(), 0)
        self.assertEqual(self.runs, 0)

    def test_a_state_that_failed_outside_the_hook_is_checked(self) -> None:
        self.mark("started")
        self.mark("failed")
        self.assertEqual(self.stop(2), 2)
        self.assertEqual(self.runs, 1)

    def test_an_end_after_a_change_during_the_checks_says_nothing_of_the_new_state(self) -> None:
        self.mark("started")
        self.mark("passed", changed=CHANGED_AGAIN)
        _ = self.stop(changed=CHANGED_AGAIN)
        self.assertEqual(self.runs, 1)

    def test_an_end_without_a_start_is_not_recorded(self) -> None:
        self.mark("passed")
        _ = self.stop()
        self.assertEqual(self.runs, 1)

    def test_each_working_copy_has_a_record_of_its_own(self) -> None:
        one = record_of(self.memory, Path("/one"))
        self.assertEqual(one, record_of(self.memory, Path("/one")))
        self.assertNotEqual(one, record_of(self.memory, Path("/two")))
        self.assertEqual(one.parent, self.memory)

    def test_a_mark_reads_no_event(self) -> None:
        # `make check-fast` calls it from a terminal, where reading would wait for input.
        class NoInput:
            def read(self) -> str:
                raise AssertionError("the mark read standard input")

        def record(_memory: Path | None = None, _working_copy: Path | None = None) -> Path:
            return self.memory / "record"

        with (
            self.git_says(CHANGED),
            patch.object(agent_guard, "record_of", record),
            patch.object(sys, "stdin", NoInput()),
        ):
            self.assertEqual(main(["started"]), 0)
        self.assertTrue((self.memory / "record").is_file())


if __name__ == "__main__":
    _ = unittest.main()
