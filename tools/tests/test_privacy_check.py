# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests for requirement PRIV-001: the repository holds no details about real people.

Sample values that the check rejects are assembled at run time, so this file
passes the check it tests.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tools import privacy_check
from tools.privacy_check import (
    GENERIC_RULES,
    ConfigurationError,
    Finding,
    added_lines,
    edited_lines,
    parse_private_terms,
    scan_diff,
    scan_lines,
    scan_message,
)

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]

PERSONAL_EMAIL = "someone" + "@" + "mailbox.nl"
NO_REPLY_EMAIL = "1234+login" + "@" + "users.noreply.github.com"
CONTRIBUTOR = "Zebedee Example <" + PERSONAL_EMAIL + ">"
HOME_PATH = "/Us" + "ers/" + "somebody/project"
PRIVATE_NETWORK_ADDRESS = "192.168." + "1.20"
INTERNATIONAL_PHONE = "+31 6 " + "1234 5678"
MOBILE_PHONE = "06-" + "12345678"
ENGLISH_FAMILY_PHRASE = "my" + " son"
DUTCH_FAMILY_PHRASE = "Mijn" + " dochter"


def generic_findings(text: str) -> list[str]:
    return [finding.rule for finding in scan_lines("sample", [(1, text)], GENERIC_RULES)]


class GenericPatterns(unittest.TestCase):
    def test_personal_email_address_is_rejected(self) -> None:
        self.assertEqual(generic_findings(f"contact {PERSONAL_EMAIL} now"), ["email address"])

    def test_no_reply_and_example_addresses_are_accepted(self) -> None:
        for address in (
            NO_REPLY_EMAIL,
            "noreply" + "@" + "anthropic.com",
            "reader" + "@" + "example.com",
            "reader" + "@" + "school.example",
        ):
            with self.subTest(address=address):
                self.assertEqual(generic_findings(f"Author <{address}>"), [])

    def test_package_version_is_not_an_email_address(self) -> None:
        self.assertEqual(generic_findings("npx orval@8.54.0 and actions/checkout@v4.1.0"), [])

    def test_home_directory_path_is_rejected(self) -> None:
        self.assertEqual(generic_findings(f"open {HOME_PATH}/file"), ["home directory path"])

    def test_service_account_home_directory_is_accepted(self) -> None:
        self.assertEqual(generic_findings("WORKDIR /home/app and /home/runner/work"), [])

    def test_phone_numbers_are_rejected(self) -> None:
        for number in (INTERNATIONAL_PHONE, MOBILE_PHONE):
            with self.subTest(number=number):
                self.assertEqual(generic_findings(f"call {number}"), ["phone number"])

    def test_private_network_address_is_rejected(self) -> None:
        self.assertEqual(generic_findings(f"host: {PRIVATE_NETWORK_ADDRESS}"), ["IP address"])

    def test_loopback_documentation_and_version_numbers_are_accepted(self) -> None:
        text = "listen 127.0.0.1 or 0.0.0.0, example 192.0.2.7, browser 131.0.6778.85"
        self.assertEqual(generic_findings(text), [])

    def test_first_person_family_phrases_are_rejected_in_english_and_dutch(self) -> None:
        for phrase in (ENGLISH_FAMILY_PHRASE, DUTCH_FAMILY_PHRASE):
            with self.subTest(phrase=phrase):
                self.assertEqual(
                    generic_findings(f"Built for {phrase}."), ["first-person family phrase"]
                )

    def test_general_description_of_the_audience_is_accepted(self) -> None:
        self.assertEqual(generic_findings("An app for kids who want to improve their reading."), [])


class PrivateTerms(unittest.TestCase):
    def findings(self, terms: list[str], text: str) -> list[Finding]:
        return list(scan_lines("sample", [(1, text)], parse_private_terms(terms)))

    def test_term_matches_as_a_whole_word_in_any_letter_case(self) -> None:
        self.assertEqual(len(self.findings(["Zebedee"], "written by ZEBEDEE.")), 1)

    def test_term_inside_a_longer_word_does_not_match(self) -> None:
        self.assertEqual(self.findings(["zeb"], "the zebra and the Zebedee"), [])

    def test_term_next_to_punctuation_or_underscore_matches(self) -> None:
        self.assertEqual(len(self.findings(["zebedee"], "path/zebedee_notes and zebedee-1")), 2)

    def test_regular_expression_line_matches(self) -> None:
        self.assertEqual(len(self.findings(["re: zeb\\w+ street"], "at Zebra Street 4")), 1)

    def test_blank_lines_and_comments_are_skipped(self) -> None:
        self.assertEqual(parse_private_terms(["", "   ", "# names", "#zebedee"]), [])

    def test_an_invalid_regular_expression_is_named_by_its_line_and_never_its_text(self) -> None:
        for line in ("re:(?P<zebedee>a)(?P<zebedee>b)", "re:zebedee(", "re:(?P=zebedee)"):
            with self.subTest(line=line), self.assertRaises(ConfigurationError) as raised:
                _ = parse_private_terms(["# names", line])
            self.assertIn("Line 2 of the private terms file", str(raised.exception))
            self.assertNotIn("zebedee", str(raised.exception).lower())

    def test_invalid_regular_expression_is_a_configuration_error(self) -> None:
        with self.assertRaises(ConfigurationError):
            _ = parse_private_terms(["re: (unclosed"])

    def test_finding_names_the_line_of_the_term_and_never_its_text(self) -> None:
        (finding,) = self.findings(["# header", "Zebedee"], "hello zebedee")
        self.assertIn("line 2 of the private terms file", finding.rule)
        self.assertNotIn("zebedee", finding.render().lower())


class DiffScanning(unittest.TestCase):
    DIFF: str = "\n".join(
        [
            "diff --git a/notes.txt b/notes.txt",
            "--- a/notes.txt",
            "+++ b/notes.txt",
            "@@ -3,0 +4,2 @@ context",
            "+first added line",
            "+++ b/not-a-header",
            "@@ -10 +12 @@",
            "-removed line",
            "+replacement line",
            "diff --git a/old.txt b/old.txt",
            "--- a/old.txt",
            "+++ /dev/null",
            "@@ -1 +0,0 @@",
            "-deleted",
        ]
    )

    def test_added_lines_carry_their_path_and_line_number(self) -> None:
        self.assertEqual(
            list(added_lines(self.DIFF)),
            [
                ("notes.txt", 4, "first added line"),
                ("notes.txt", 5, "++ b/not-a-header"),
                ("notes.txt", 12, "replacement line"),
            ],
        )

    def test_an_added_line_is_checked_even_when_its_file_has_no_name_that_can_be_read(
        self,
    ) -> None:
        diff = "\n".join(
            [
                "diff --git x/notes.txt y/notes.txt",
                "--- x/notes.txt",
                "+++ y/notes.txt",
                "@@ -0,0 +1 @@",
                "+added line",
            ]
        )
        self.assertEqual(list(added_lines(diff)), [("(file without a name)", 1, "added line")])

    def test_lockfile_is_exempt_from_generic_patterns_but_not_from_private_terms(self) -> None:
        diff = "\n".join(
            [
                "diff --git a/uv.lock b/uv.lock",
                "--- a/uv.lock",
                "+++ b/uv.lock",
                "@@ -0,0 +1,2 @@",
                f"+address = {PRIVATE_NETWORK_ADDRESS}",
                "+owner = zebedee",
            ]
        )
        findings = list(scan_diff(diff, "", GENERIC_RULES, parse_private_terms(["zebedee"])))
        self.assertEqual(
            [(finding.location, finding.line) for finding in findings], [("uv.lock", 2)]
        )


class CommitMessage(unittest.TestCase):
    def rules_found(
        self, message: str, terms: tuple[str, ...] = (), *, edited: bool = False
    ) -> list[str]:
        private = parse_private_terms(terms)
        found = scan_message("commit message", message, GENERIC_RULES, private, edited=edited)
        return [finding.rule for finding in found]

    def test_comments_and_everything_below_the_scissors_line_are_ignored(self) -> None:
        message = "\n".join(
            [
                "feat: add timer",
                "# a comment",
                "",
                "Reason for the change.",
                privacy_check.SCISSORS,
                "+a diff line shown by git commit --verbose",
            ]
        )
        self.assertEqual(
            [
                (number, line)
                for number, line, is_comment in edited_lines(message)
                if not is_comment
            ],
            [(1, "feat: add timer"), (3, ""), (4, "Reason for the change.")],
        )

    def test_every_line_of_a_message_that_git_stores_as_written_is_checked(self) -> None:
        # Git removes a comment and what follows the scissors line only when its editor opened.
        for line in (
            f"# written on {ENGLISH_FAMILY_PHRASE.replace('my', 'our')}'s computer",
            "# He lost the streak.",
            f"#{PERSONAL_EMAIL}",
        ):
            with self.subTest(line=line):
                self.assertNotEqual(self.rules_found(f"#42 quick fix\n\n{line}"), [])
        below = f"fix: streak\n{privacy_check.SCISSORS}\nmail {PERSONAL_EMAIL}"
        self.assertEqual(self.rules_found(below), ["email address"])

    def test_comment_of_an_edited_message_is_checked_for_personal_information(self) -> None:
        template = (
            "feat: add timer\n\n"
            "# Please enter the commit message for your changes. Lines starting\n"
            "# with '#' will be ignored, and an empty message aborts the commit.\n#\n"
            f"# Author:    {CONTRIBUTOR}\n"
            f"# Committer: {CONTRIBUTOR}\n"
            "# Date:      Sat Mar 14 16:00:00 2026 +0100\n#\n"
            "# On branch about-us\n# Changes to be committed:\n#\tnew file:   docs/about-us.md\n"
        )
        self.assertEqual(self.rules_found(template, edited=True), [])
        for line, rule in (
            (f"# mail {PERSONAL_EMAIL}", "email address"),
            (f"# for {DUTCH_FAMILY_PHRASE}", "first-person family phrase"),
            ("# found by Zebedee", "private term (line 1 of the private terms file)"),
        ):
            with self.subTest(line=line):
                found = self.rules_found(template + line, terms=("zebedee",), edited=True)
                self.assertEqual(found, [rule])
        diff = f"{template}{privacy_check.SCISSORS}\n+mail {PERSONAL_EMAIL}\n"
        self.assertEqual(self.rules_found(diff, edited=True), [])

    def test_impersonal_message_is_accepted(self) -> None:
        message = (
            "fix: keep the timer running while the tab is hidden\n\n"
            "Buffered I/O hid the tick.\nRefs: SES-001"
        )
        self.assertEqual(self.rules_found(message), [])

    def test_narration_with_a_personal_pronoun_is_rejected(self) -> None:
        for sentence in (
            "He lost the streak on his tablet.",
            "I saw it this morning.",
            "It broke for us.",
        ):
            with self.subTest(sentence=sentence):
                rules = self.rules_found(f"fix: streak\n\n{sentence}")
                self.assertEqual(set(rules), {"personal pronoun in a commit message"})

    def test_identity_trailer_may_name_a_contributor(self) -> None:
        message = f"feat: add timer\n\nCo-authored-by: {CONTRIBUTOR}\nSigned-off-by: {CONTRIBUTOR}"
        self.assertEqual(self.rules_found(message, terms=("zebedee",)), [])

    def test_contributor_named_outside_a_trailer_is_rejected(self) -> None:
        rules = self.rules_found("fix: bug that Zebedee found", terms=("zebedee",))
        self.assertEqual(rules, ["private term (line 1 of the private terms file)"])

    def test_personal_pronoun_in_a_file_is_accepted(self) -> None:
        self.assertEqual(generic_findings("label: My books"), [])


class CommandLine(unittest.TestCase):
    """The check as the git hooks and CI run it, in a temporary repository."""

    root: Path
    work_tree: Path
    terms: Path
    environment: dict[str, str]

    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.work_tree = self.root / "work"
        self.work_tree.mkdir()
        self.terms = self.root / "private-terms.txt"
        _ = self.terms.write_text("zebedee\n", encoding="utf-8")
        self.environment = {
            "PATH": os.environ["PATH"],
            "HOME": str(self.root),
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_AUTHOR_NAME": "Zebedee Example",
            "GIT_AUTHOR_EMAIL": PERSONAL_EMAIL,
            "GIT_COMMITTER_NAME": "Zebedee Example",
            "GIT_COMMITTER_EMAIL": PERSONAL_EMAIL,
            "PYTHONPATH": str(REPOSITORY_ROOT),
            privacy_check.PRIVATE_TERMS_ENV: str(self.terms),
        }
        self.git("init", "--quiet", "--initial-branch=main")

    def git(self, *arguments: str) -> None:
        _ = subprocess.run(
            ["git", *arguments],
            cwd=self.work_tree,
            env=self.environment,
            check=True,
            capture_output=True,
        )

    def check(self, *arguments: str, stdin: str = "") -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-m", "tools.privacy_check", *arguments],
            cwd=self.work_tree,
            env=self.environment,
            input=stdin,
            capture_output=True,
            encoding="utf-8",
            check=False,
        )

    def stage(self, name: str, content: str) -> None:
        _ = (self.work_tree / name).write_text(content, encoding="utf-8")
        self.git("add", name)

    def test_clean_staged_change_passes_under_a_contributor_identity(self) -> None:
        self.stage("readme.txt", "An app for kids who want to improve their reading.\n")
        result = self.check("staged")
        self.assertEqual((result.returncode, result.stderr), (0, ""))

    def test_staged_private_term_is_rejected_without_printing_it(self) -> None:
        self.stage("readme.txt", "line one\nMade by Zebedee.\n")
        result = self.check("staged")
        self.assertEqual(result.returncode, 1)
        self.assertIn("readme.txt:2:9: private term", result.stderr)
        self.assertNotIn("zebedee", result.stderr.lower())

    def test_private_term_in_a_file_name_is_rejected(self) -> None:
        self.stage("zebedee-notes.txt", "nothing personal\n")
        result = self.check("staged")
        self.assertEqual(result.returncode, 1)
        self.assertIn("(file name)", result.stderr)

    def stage_in_directory(self, name: str) -> None:
        (self.work_tree / name).parent.mkdir(parents=True, exist_ok=True)
        self.stage(name, "nothing personal\n")

    def test_email_address_in_the_name_of_an_added_file_is_rejected(self) -> None:
        for name in (
            f"notes-{PERSONAL_EMAIL}.txt",
            f"notes/{PERSONAL_EMAIL}/first.txt",
            f"{PERSONAL_EMAIL}.tar.gz",
        ):
            with self.subTest(name=name):
                self.stage_in_directory(name)
                result = self.check("staged")
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertIn(f"{name} (file name):1:", result.stderr)
                self.assertIn(": email address in a file name. Rename the file", result.stderr)
                self.git("rm", "--quiet", "--cached", name)

    def test_ordinary_name_of_an_added_file_passes(self) -> None:
        for name in (
            "web/src/components/home" + "/HomeScreen.tsx",
            "docs/Users" + "/guide.md",
            f"backup{HOME_PATH}/notes.txt",
            "web/public/logo" + "@" + "2x.png",
            "web/patches/preact" + "@" + "10.19.3.patch",
            "someone" + "@" + "example.com.txt",
            "migrations/06" + "12345678.sql",
            f"call {INTERNATIONAL_PHONE}.txt",
            f"hosts/{PRIVATE_NETWORK_ADDRESS}.txt",
        ):
            with self.subTest(name=name):
                self.stage_in_directory(name)
                result = self.check("staged")
                self.assertEqual((result.returncode, result.stderr), (0, ""))

    def test_staged_removal_of_a_file_with_a_personal_detail_in_its_name_passes(self) -> None:
        name = f"notes-{PERSONAL_EMAIL}.txt"
        self.stage(name, "nothing personal\n")
        self.git("commit", "--quiet", "-m", "chore: first")
        self.git("rm", "--quiet", name)
        result = self.check("staged")
        self.assertEqual((result.returncode, result.stderr), (0, ""))

    def test_missing_private_terms_file_stops_the_check(self) -> None:
        self.terms.unlink()
        result = self.check("staged")
        self.assertEqual(result.returncode, 2)
        self.assertIn("private terms file is missing", result.stderr)

    def test_commit_message_with_a_family_phrase_is_rejected(self) -> None:
        message = self.root / "COMMIT_EDITMSG"
        _ = message.write_text(
            f"feat: timer\n\nRequested by {ENGLISH_FAMILY_PHRASE}.\n", encoding="utf-8"
        )
        result = self.check("message", str(message))
        self.assertEqual(result.returncode, 1)
        self.assertIn("commit message:3:", result.stderr)

    def test_revision_range_checks_content_and_message_of_each_commit(self) -> None:
        self.stage("a.txt", "clean\n")
        self.git("commit", "--quiet", "-m", "chore: first")
        self.stage("b.txt", f"server at {PRIVATE_NETWORK_ADDRESS}\n")
        self.git("commit", "--quiet", "-m", "chore: by zebedee")
        result = self.check("range", "HEAD~1..HEAD")
        self.assertEqual(result.returncode, 1)
        for expected in ("message of ", ":b.txt:1:11: IP address"):
            with self.subTest(expected=expected):
                self.assertIn(expected, result.stderr)
        self.assertNotIn("zebedee", result.stderr.lower())
        self.assertEqual(self.check("range", "HEAD~1").returncode, 0)

    def test_revision_range_checks_the_file_names_of_each_commit(self) -> None:
        self.stage("a.txt", "clean\n")
        self.git("commit", "--quiet", "-m", "chore: first")
        self.stage("notes-zebedee.txt", "nothing personal\n")
        self.git("commit", "--quiet", "-m", "chore: second")
        result = self.check("range", "HEAD~1..HEAD")
        self.assertEqual(result.returncode, 1)
        self.assertIn(" (file name):1:7: private term", result.stderr)
        self.assertNotIn("zebedee", result.stderr.lower())

    def test_revision_range_checks_the_names_of_the_files_that_a_commit_adds(self) -> None:
        name = f"notes-{PERSONAL_EMAIL}.txt"
        self.stage("a.txt", "clean\n")
        self.git("commit", "--quiet", "-m", "chore: first")
        self.stage(name, "nothing personal\n")
        self.git("commit", "--quiet", "-m", "chore: second")
        self.stage(name, "still nothing personal\n")
        self.git("commit", "--quiet", "-m", "chore: third")
        self.git("rm", "--quiet", name)
        self.git("commit", "--quiet", "-m", "chore: fourth")
        result = self.check("range", "HEAD~3..HEAD~2")
        self.assertEqual(result.returncode, 1)
        self.assertIn(
            f":{privacy_check.WITHHELD_NAME} (file name):1:1: email address in a file name",
            result.stderr,
        )
        # CI keeps what a range prints, so a name that holds a finding is withheld.
        self.assertNotIn(PERSONAL_EMAIL, result.stderr)
        later = self.check("range", "HEAD~2..HEAD")
        self.assertEqual((later.returncode, later.stderr), (0, ""))

    def test_revision_range_withholds_a_name_with_a_private_term_and_a_personal_detail(
        self,
    ) -> None:
        self.stage("a.txt", "clean\n")
        self.git("commit", "--quiet", "-m", "chore: first")
        self.stage(f"zebedee-{PERSONAL_EMAIL}.txt", "nothing personal\n")
        self.git("commit", "--quiet", "-m", "chore: second")
        result = self.check("range", "HEAD~1..HEAD")
        self.assertEqual(result.returncode, 1)
        self.assertIn(f":{privacy_check.WITHHELD_NAME} (file name):1:", result.stderr)
        self.assertIn(": email address in a file name", result.stderr)
        self.assertNotIn("zebedee", result.stderr.lower())

    def test_revision_range_accepts_the_commit_that_removes_a_file(self) -> None:
        self.stage("notes-zebedee.txt", "nothing personal\n")
        self.git("commit", "--quiet", "-m", "chore: first")
        self.git("rm", "--quiet", "notes-zebedee.txt")
        self.git("commit", "--quiet", "-m", "chore: second")
        result = self.check("range", "HEAD~1..HEAD")
        self.assertEqual((result.returncode, result.stderr), (0, ""))

    # --- What a change cannot hide from the check ------------------------------

    def commit(self, subject: str = "chore: change") -> None:
        self.git("add", "--all")
        self.git("commit", "--quiet", "-m", subject)

    def write(self, name: str, content: str) -> None:
        _ = (self.work_tree / name).write_text(content, encoding="utf-8")

    def assert_content_is_checked(self, mode: str, count: int = 1) -> None:
        """The change holds `count` files with a private term and an email address."""
        self.git("add", "--all")
        if mode == "range":
            self.git("commit", "--quiet", "-m", "chore: change")
        result = self.check("range", "HEAD~1..HEAD") if mode == "range" else self.check("staged")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(result.stderr.count(": private term"), count, result.stderr)
        self.assertEqual(result.stderr.count(": email address"), count, result.stderr)

    def test_a_file_that_git_is_told_not_to_compare_is_checked(self) -> None:
        attributes = ("*.dat -diff", "*.dat binary", "*.dat diff=hidden", "*.dat -text")
        for mode in ("staged", "range"):
            for line in attributes:
                with self.subTest(mode=mode, attributes=line):
                    self.setUp()
                    self.stage("a.txt", "clean\n")
                    self.git("commit", "--quiet", "-m", "chore: first")
                    self.git("config", "diff.hidden.binary", "true")
                    self.git("config", "diff.hidden.textconv", "true")
                    self.git("config", "diff.hidden.command", "true")
                    self.write(".gitattributes", line + "\n")
                    self.write("notes.dat", f"Made by Zebedee.\nmail {PERSONAL_EMAIL}\n")
                    self.assert_content_is_checked(mode)

    def test_a_file_whose_name_git_quotes_is_checked(self) -> None:
        names = (
            'no"tes.txt',
            "no\\tes.txt",
            "no\ttes.txt",
            "no\ntes.txt",
            "no tes.txt",
            "nötes.txt",
        )
        for mode in ("staged", "range"):
            with self.subTest(mode=mode):
                self.setUp()
                self.stage("a.txt", "clean\n")
                self.git("commit", "--quiet", "-m", "chore: first")
                for name in names:
                    self.write(name, f"Made by Zebedee.\nmail {PERSONAL_EMAIL}\n")
                self.assert_content_is_checked(mode, count=len(names))

    def test_a_line_of_a_file_that_looks_like_the_start_of_a_diff_hides_nothing(self) -> None:
        # Python counts each of these characters as the end of a line; git counts none.
        for mode in ("staged", "range"):
            for separator in ("\r", "\f", "\v", "\x1c", "\x85", "\u2028"):
                with self.subTest(mode=mode, separator=separator):
                    self.setUp()
                    self.stage("a.txt", "clean\n")
                    self.git("commit", "--quiet", "-m", "chore: first")
                    content = (
                        f"clean{separator}diff --git a/notes.txt b/notes.txt\n"
                        f"Made by Zebedee.\nmail {PERSONAL_EMAIL}\n"
                    )
                    _ = (self.work_tree / "notes.txt").write_bytes(content.encode())
                    self.assert_content_is_checked(mode)

    def test_a_finding_names_a_file_as_it_is_called(self) -> None:
        self.write("no tes.txt", f"mail {PERSONAL_EMAIL}\n")
        self.write('no"tes.txt', f"mail {PERSONAL_EMAIL}\n")
        self.git("add", "--all")
        result = self.check("staged")
        self.assertIn("  no tes.txt:1:6: email address", result.stderr)
        self.assertIn('  no"tes.txt:1:6: email address', result.stderr)

    def test_the_git_configuration_of_a_contributor_hides_nothing(self) -> None:
        settings = (
            ("diff.noprefix", "true"),
            ("diff.mnemonicPrefix", "true"),
            ("diff.srcPrefix", "old/"),
            ("diff.dstPrefix", "new/"),
            ("diff.external", "true"),
            ("diff.renames", "copies"),
            ("diff.relative", "true"),
            ("diff.interHunkContext", "3"),
            ("color.ui", "always"),
            ("core.quotePath", "true"),
        )
        for mode in ("staged", "range"):
            for name, value in settings:
                with self.subTest(mode=mode, setting=name):
                    self.setUp()
                    self.stage("a.txt", "clean\n")
                    self.git("commit", "--quiet", "-m", "chore: first")
                    self.git("config", name, value)
                    self.write("nötes.txt", f"Made by Zebedee.\nmail {PERSONAL_EMAIL}\n")
                    self.assert_content_is_checked(mode)

    def test_a_renamed_file_is_checked_under_its_new_name(self) -> None:
        self.stage("a.txt", "clean\n" * 20)
        self.git("commit", "--quiet", "-m", "chore: first")
        self.git("mv", "a.txt", "notes-zebedee.txt")
        staged = self.check("staged")
        self.assertEqual(staged.returncode, 1)
        self.git("commit", "--quiet", "-m", "chore: second")
        committed = self.check("range", "HEAD~1..HEAD")
        self.assertEqual(committed.returncode, 1)
        self.assertNotIn("zebedee", committed.stderr.lower())

    def test_revision_range_withholds_a_file_name_that_holds_a_private_term(self) -> None:
        self.stage("a.txt", "clean\n")
        self.git("commit", "--quiet", "-m", "chore: first")
        self.stage("notes-zebedee.txt", f"mail {PERSONAL_EMAIL}\n")
        self.git("commit", "--quiet", "-m", "chore: second")
        result = self.check("range", "HEAD~1..HEAD")
        self.assertEqual(result.returncode, 1)
        self.assertIn(":(file name withheld):1:6: email address", result.stderr)
        self.assertNotIn("zebedee", result.stderr.lower())

    # --- The private terms of a run ---------------------------------------------

    def test_a_run_with_private_terms_says_nothing_about_them(self) -> None:
        for arguments in (("terms",), ("terms", "--secret", "PRIVATE_TERMS")):
            with self.subTest(arguments=arguments):
                result = self.check(*arguments)
                self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "", ""))

    def test_a_run_without_private_terms_says_that_only_the_patterns_ran(self) -> None:
        for content in ("", "\n", "# no terms\n\n"):
            with self.subTest(content=content):
                _ = self.terms.write_text(content, encoding="utf-8")
                result = self.check("terms")
                self.assertEqual((result.returncode, result.stderr), (0, ""))
                self.assertIn("only the committed patterns ran", result.stdout)
                self.assertIn("`make privacy-check`", result.stdout)

    def test_a_run_that_needs_the_private_terms_fails_without_them(self) -> None:
        _ = self.terms.write_text("\n", encoding="utf-8")
        result = self.check("terms", "--secret", "PRIVATE_TERMS")
        self.assertEqual((result.returncode, result.stdout), (2, ""))
        self.assertIn("the secret PRIVATE_TERMS", result.stderr)

    def test_text_from_standard_input_is_checked_under_its_label(self) -> None:
        result = self.check(
            "text", "--label", "pull request title", stdin=f"fix for {PERSONAL_EMAIL}\n"
        )
        self.assertEqual(result.returncode, 1)
        self.assertIn("pull request title:1:9: email address", result.stderr)


if __name__ == "__main__":
    _ = unittest.main()
