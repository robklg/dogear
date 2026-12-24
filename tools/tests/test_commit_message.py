# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests for the form of the first line of a commit message."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tools import privacy_check
from tools.commit_message import TYPES, first_line, follows_the_form
from tools.privacy_check import EDITOR_VARIABLE, NO_EDITOR

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
HOOK = REPOSITORY_ROOT / "tools" / "githooks" / "commit-msg"
EDITOR = """#!/bin/sh
printf 'feat: add timer\\n\\n' | cat - "$1" > "$1.new" && mv "$1.new" "$1"
"""


class Form(unittest.TestCase):
    def test_a_type_and_a_description_follow_the_form(self) -> None:
        for line in (
            *(f"{kind}: show the reading time of a book" for kind in TYPES),
            "feat(books): show the reading time",
            "feat!: remove the page count of a book",
            "fix(reading-session)!: reject a stop before the start",
        ):
            with self.subTest(line=line):
                self.assertTrue(follows_the_form(line))

    def test_a_line_without_a_type_a_colon_or_a_description_does_not(self) -> None:
        for line in (
            "Updated some stuff",
            "feature: show the reading time",
            "Feat: show the reading time",
            "feat show the reading time",
            "feat:show the reading time",
            "feat: ",
            "feat:",
            "feat(): show the reading time",
            "feat (books): show the reading time",
            " feat: show the reading time",
            "wip",
        ):
            with self.subTest(line=line):
                self.assertFalse(follows_the_form(line))

    def test_a_message_that_git_writes_itself_is_exempt(self) -> None:
        for line in (
            "Merge branch 'main' into build/reading-time",
            "Merge pull request #12 from example/reading-time",
            "Merge remote-tracking branch 'origin/main'",
            'Revert "feat: show the reading time"',
            'Reapply "feat: show the reading time"',
            "fixup! feat: show the reading time",
            "squash! feat: show the reading time",
            "amend! feat: show the reading time",
        ):
            with self.subTest(line=line):
                self.assertTrue(follows_the_form(line))

    def test_the_first_line_is_the_first_one_that_git_keeps(self) -> None:
        message = "# This is a combination of 2 commits.\n\nfeat: add timer\n\nReason.\n"
        self.assertEqual(first_line(message, edited=True), "feat: add timer")
        self.assertIsNone(first_line("\n# Only a comment.\n", edited=True))
        # Without its editor, git stores every line as it is written.
        self.assertEqual(
            first_line("\n#42 quick fix\n\nfeat: add timer\n", edited=False), "#42 quick fix"
        )
        self.assertIsNone(first_line("\n \n", edited=False))


class Repository(unittest.TestCase):
    """A temporary repository, and the check as a command."""

    root: Path
    environment: dict[str, str]

    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.environment = {
            "PATH": os.environ["PATH"],
            "HOME": str(self.root),
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_AUTHOR_NAME": "Example Contributor",
            "GIT_AUTHOR_EMAIL": "contributor" + "@" + "example.com",
            "GIT_COMMITTER_NAME": "Example Contributor",
            "GIT_COMMITTER_EMAIL": "contributor" + "@" + "example.com",
            "PYTHONPATH": str(REPOSITORY_ROOT),
        }
        self.git("init", "--quiet", "--initial-branch=main")

    def git(self, *arguments: str) -> None:
        _ = subprocess.run(
            ["git", *arguments],
            cwd=self.root,
            env=self.environment,
            check=True,
            capture_output=True,
        )

    def commit(self, subject: str) -> None:
        self.git("commit", "--quiet", "--allow-empty", "-m", subject)

    def check(self, *arguments: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-m", "tools.commit_message", *arguments],
            cwd=self.root,
            env=self.environment,
            capture_output=True,
            encoding="utf-8",
            check=False,
        )

    def message_file(self, message: str) -> str:
        path = self.root / "COMMIT_EDITMSG"
        _ = path.write_text(message, encoding="utf-8")
        return str(path)


class CommandLine(Repository):
    """The check as the git hook and CI run it."""

    def test_a_message_in_the_form_passes(self) -> None:
        result = self.check("file", self.message_file("feat: add timer\n\nReason.\n"))
        self.assertEqual((result.returncode, result.stderr), (0, ""))

    def test_a_message_in_another_form_is_rejected_with_the_form_to_write(self) -> None:
        result = self.check("file", self.message_file("Updated some stuff\n"))
        self.assertEqual(result.returncode, 1)
        self.assertIn("commit message: the first line", result.stderr)
        self.assertIn("<type>: <what changed>", result.stderr)
        self.assertIn(", ".join(TYPES), result.stderr)
        # The privacy check reads the text. This check never repeats it.
        self.assertNotIn("Updated", result.stderr)

    def test_a_message_without_a_line_is_left_to_git(self) -> None:
        result = self.check("file", self.message_file("# Only a comment.\n"))
        self.assertEqual((result.returncode, result.stderr), (0, ""))

    def test_a_first_line_that_git_stores_as_a_comment_is_rejected_with_the_reason(self) -> None:
        self.environment[EDITOR_VARIABLE] = NO_EDITOR
        result = self.check(
            "file", self.message_file("#42 quick fix of stuff\n\nfeat: add timer\n")
        )
        self.assertEqual(result.returncode, 1)
        self.assertIn("starts with `#`", result.stderr)
        self.assertIn("git stores", result.stderr)

    def test_a_message_file_that_does_not_exist_stops_the_check(self) -> None:
        result = self.check("file", str(self.root / "no-such-file"))
        self.assertEqual(result.returncode, 2)
        self.assertEqual(len(result.stderr.splitlines()), 1, result.stderr)
        self.assertIn("cannot run", result.stderr)

    def test_a_link_to_an_agent_session_is_rejected_anywhere_in_a_message(self) -> None:
        link = "https://claude.ai/code/" + "session_abc"
        for message in (
            f"feat: add timer\n\nClaude-Session: {link}\n",
            f"feat: add timer\n\nFound in {link} today.\n",
            f'Revert "x"\n\n{link}\n',
        ):
            with self.subTest(message=message):
                result = self.check("file", self.message_file(message))
                self.assertEqual(result.returncode, 1)
                self.assertIn("commit message: a link to an agent session", result.stderr)
                self.assertNotIn("session_abc", result.stderr)
        self.commit(f"feat: add timer\n\n{link}")
        stored = self.check("range", "HEAD")
        self.assertEqual(stored.returncode, 1)
        self.assertIn("a link to an agent session", stored.stderr)

    def test_revision_range_checks_the_message_of_each_commit(self) -> None:
        self.commit("chore: first")
        self.commit("Updated some stuff")
        self.commit('Revert "Updated some stuff"')
        self.commit("fix: third")
        result = self.check("range", "HEAD~3..HEAD")
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stderr.count("message of "), 1, result.stderr)
        self.assertEqual(self.check("range", "HEAD~2..HEAD").returncode, 0)
        self.commit("#42 quick fix of stuff")
        stored = self.check("range", "HEAD~1..HEAD")
        self.assertEqual(stored.returncode, 1)
        self.assertIn("starts with `#`", stored.stderr)

    def test_a_range_that_git_cannot_read_stops_the_check(self) -> None:
        result = self.check("range", "no-such-branch..HEAD")
        self.assertEqual(result.returncode, 2)
        self.assertIn("cannot run", result.stderr)

    def test_the_hook_rejects_a_message_in_another_form(self) -> None:
        results = [
            subprocess.run(
                ["/bin/sh", str(HOOK), self.message_file(message)],
                cwd=REPOSITORY_ROOT,
                env={**self.environment, privacy_check.PRIVATE_TERMS_ENV: os.devnull},
                capture_output=True,
                encoding="utf-8",
                check=False,
            )
            for message in ("Updated some stuff\n", "chore: update the tools\n")
        ]
        self.assertEqual([result.returncode for result in results], [1, 0], results)
        self.assertIn("commit message: the first line", results[0].stderr)


class Hooks(Repository):
    """A commit that real git makes through the hooks of this repository."""

    editor: str

    def setUp(self) -> None:
        super().setUp()
        self.environment[privacy_check.PRIVATE_TERMS_ENV] = os.devnull
        # A script that writes the subject above the template of git, as a person does.
        editor = self.root.parent / f"{self.root.name}-editor"
        self.addCleanup(editor.unlink)
        _ = editor.write_text(EDITOR, encoding="utf-8")
        editor.chmod(0o755)
        self.editor = str(editor)
        self.stage("a timer\n")

    def stage(self, content: str) -> None:
        _ = (self.root / "timer.txt").write_text(content, encoding="utf-8")
        self.git("add", "timer.txt")

    def commit_through_the_hooks(
        self, *arguments: str, editor: str = ""
    ) -> subprocess.CompletedProcess[str]:
        environment = {**self.environment, EDITOR_VARIABLE: editor} if editor else self.environment
        return subprocess.run(
            ["git", "-c", f"core.hooksPath={HOOK.parent}", "commit", *arguments],
            cwd=self.root,
            env=environment,
            capture_output=True,
            encoding="utf-8",
            check=False,
        )

    def subject(self) -> str:
        shown = subprocess.run(
            ["git", "log", "-1", "--format=%s"],
            cwd=self.root,
            env=self.environment,
            capture_output=True,
            encoding="utf-8",
            check=False,
        )
        return shown.stdout.strip()

    def test_a_message_typed_in_the_editor_above_the_comments_of_git_passes(self) -> None:
        for arguments in ((), ("--verbose",), ("--amend", "--reset-author")):
            with self.subTest(arguments=arguments):
                self.stage(f"a timer, {arguments}\n")
                result = self.commit_through_the_hooks(*arguments, editor=self.editor)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(self.subject(), "feat: add timer")

    def test_a_first_line_that_starts_as_a_comment_is_rejected_without_an_editor(self) -> None:
        result = self.commit_through_the_hooks("-m", "#42 quick fix of stuff", "-m", "fix: stuff")
        self.assertEqual(result.returncode, 1)
        self.assertIn("starts with `#`", result.stderr)
        self.assertEqual(self.subject(), "")

    def test_a_line_that_starts_as_a_comment_is_read_without_an_editor(self) -> None:
        family = "our" + " family"
        result = self.commit_through_the_hooks(
            "-m", "fix: stuff", "-m", f"# written on {family} computer"
        )
        self.assertEqual(result.returncode, 1)
        self.assertIn("commit message:3:", result.stderr)
        self.assertEqual(self.subject(), "")

    def test_a_stored_message_is_read_whole_in_a_revision_range(self) -> None:
        family = "our" + " family"
        self.git("commit", "--quiet", "-m", "fix: stuff", "-m", f"# written on {family} computer")
        result = subprocess.run(
            [sys.executable, "-m", "tools.privacy_check", "range", "HEAD"],
            cwd=self.root,
            env=self.environment,
            capture_output=True,
            encoding="utf-8",
            check=False,
        )
        self.assertEqual(result.returncode, 1)
        self.assertIn("first-person family phrase", result.stderr)


if __name__ == "__main__":
    _ = unittest.main()
