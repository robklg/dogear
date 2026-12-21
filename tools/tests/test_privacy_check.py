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


class Push(unittest.TestCase):
    """The pre-push check, with a local bare repository as the remote."""

    root: Path
    work_tree: Path
    remote: Path
    environment: dict[str, str]
    zero: str = "0" * 40

    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.work_tree = self.root / "work"
        self.remote = self.root / "remote.git"
        self.work_tree.mkdir()
        terms = self.root / "private-terms.txt"
        _ = terms.write_text("zebedee\n", encoding="utf-8")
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
            privacy_check.PRIVATE_TERMS_ENV: str(terms),
        }
        _ = self.git("init", "--quiet", "--bare", str(self.remote), cwd=self.root)
        _ = self.git("init", "--quiet", "--initial-branch=main")
        _ = self.git("remote", "add", "origin", str(self.remote))
        _ = self.commit("a.txt", "clean\n", "chore: first")

    def git(self, *arguments: str, cwd: Path | None = None) -> str:
        completed = subprocess.run(
            ["git", *arguments],
            cwd=cwd or self.work_tree,
            env=self.environment,
            check=True,
            capture_output=True,
            encoding="utf-8",
        )
        return completed.stdout.strip()

    def commit(self, name: str, content: str, subject: str = "chore: change") -> str:
        _ = (self.work_tree / name).write_text(content, encoding="utf-8")
        _ = self.git("add", name)
        _ = self.git("commit", "--quiet", "--no-verify", "-m", subject)
        return self.git("rev-parse", "HEAD")

    def publish(self, *refs: str) -> None:
        _ = self.git("push", "--quiet", "--no-verify", "origin", *refs)

    def line(self, local: str, remote_ref: str, remote: str | None = None) -> str:
        sha = self.git("rev-parse", local) if local != "delete" else self.zero
        return f"{local} {sha} {remote_ref} {remote or self.zero}\n"

    def remote_sha(self, ref: str) -> str:
        return self.git("rev-parse", ref, cwd=self.remote)

    def push_check(self, stdin: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-m", "tools.privacy_check", "push", "origin", str(self.remote)],
            cwd=self.work_tree,
            env=self.environment,
            input=stdin,
            capture_output=True,
            encoding="utf-8",
            check=False,
        )

    def assert_refused(self, result: subprocess.CompletedProcess[str], expected: str) -> None:
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn(expected, result.stderr)
        self.assertNotIn("zebedee", result.stderr.lower())
        self.assertNotIn(PERSONAL_EMAIL, result.stderr)

    def test_a_clean_push_passes(self) -> None:
        result = self.push_check(self.line("main", "refs/heads/main"))
        self.assertEqual((result.returncode, result.stderr), (0, ""))

    def test_a_push_of_nothing_passes(self) -> None:
        self.assertEqual(self.push_check("").returncode, 0)

    def test_a_private_term_in_a_file_is_refused(self) -> None:
        _ = self.commit("b.txt", "Made by Zebedee.\n")
        result = self.push_check(self.line("main", "refs/heads/main"))
        self.assert_refused(result, ":b.txt:1:9: private term")

    def test_a_finding_in_a_commit_message_is_refused(self) -> None:
        _ = self.commit("b.txt", "clean\n", f"chore: {ENGLISH_FAMILY_PHRASE}")
        result = self.push_check(self.line("main", "refs/heads/main"))
        self.assert_refused(result, "message of ")

    def test_a_private_term_in_a_remote_ref_name_is_refused(self) -> None:
        result = self.push_check(self.line("main", "refs/heads/zebedee-notes"))
        self.assert_refused(result, "name of a remote ref:1:")

    def test_an_email_address_in_a_tag_message_is_refused(self) -> None:
        _ = self.git("tag", "--annotate", "--message", f"release for {PERSONAL_EMAIL}", "v1")
        result = self.push_check(self.line("v1", "refs/tags/v1"))
        self.assert_refused(result, "message of a tag:1:")

    def test_a_tag_of_a_tag_is_read_through(self) -> None:
        _ = self.git("tag", "--annotate", "--message", "release", "inner")
        _ = self.git(
            "tag", "--annotate", "--message", f"{PRIVATE_NETWORK_ADDRESS}", "outer", "inner"
        )
        result = self.push_check(self.line("outer", "refs/tags/outer"))
        self.assert_refused(result, "message of a tag:1:")

    def test_a_commit_made_with_no_verify_is_caught(self) -> None:
        _ = self.commit("b.txt", f"server at {PRIVATE_NETWORK_ADDRESS}\n")
        result = self.push_check(self.line("main", "refs/heads/main"))
        self.assert_refused(result, "IP address")

    def test_a_term_added_after_the_commit_is_caught(self) -> None:
        _ = self.commit("b.txt", "Made by Quentin.\n")
        stdin = self.line("main", "refs/heads/main")
        self.assertEqual(self.push_check(stdin).returncode, 0)
        terms = Path(self.environment[privacy_check.PRIVATE_TERMS_ENV])
        _ = terms.write_text("zebedee\nquentin\n", encoding="utf-8")
        result = self.push_check(stdin)
        self.assert_refused(result, ":b.txt:1:9: private term")
        self.assertNotIn("quentin", result.stderr.lower())

    def test_a_new_branch_checks_its_commits_that_the_remote_lacks(self) -> None:
        self.publish("main")
        _ = self.git("checkout", "--quiet", "-b", "feature")
        _ = self.commit("b.txt", f"server at {PRIVATE_NETWORK_ADDRESS}\n")
        result = self.push_check(self.line("feature", "refs/heads/feature"))
        self.assert_refused(result, "IP address")
        self.assertEqual(result.stderr.count("IP address"), 1)

    def test_a_new_branch_of_a_remote_without_tracking_refs_checks_every_commit(self) -> None:
        self.stage_history_finding()
        result = self.push_check(self.line("main", "refs/heads/main"))
        self.assert_refused(result, "IP address")

    def stage_history_finding(self) -> None:
        _ = self.commit("b.txt", f"server at {PRIVATE_NETWORK_ADDRESS}\n")
        _ = self.commit("c.txt", "clean\n")

    def test_a_push_to_an_existing_branch_checks_only_the_new_commits(self) -> None:
        self.stage_history_finding()
        self.publish("main")
        before = self.remote_sha("main")
        _ = self.commit("d.txt", "clean\n")
        result = self.push_check(self.line("main", "refs/heads/main", before))
        self.assertEqual((result.returncode, result.stderr), (0, ""))

    def test_a_remote_object_that_is_not_in_this_repository_checks_every_commit(self) -> None:
        self.stage_history_finding()
        unknown = "1" * 40
        result = self.push_check(self.line("main", "refs/heads/main", unknown))
        self.assert_refused(result, "IP address")

    def test_a_deletion_passes(self) -> None:
        stdin = f"(delete) {self.zero} refs/heads/{'zebedee'} {'1' * 40}\n"
        result = self.push_check(stdin)
        self.assertEqual((result.returncode, result.stderr), (0, ""))

    def test_the_commits_of_a_merged_branch_are_checked(self) -> None:
        self.publish("main")
        before = self.remote_sha("main")
        _ = self.git("checkout", "--quiet", "-b", "side")
        _ = self.commit("b.txt", f"server at {PRIVATE_NETWORK_ADDRESS}\n")
        _ = self.commit("c.txt", "clean\n")
        _ = self.git("checkout", "--quiet", "main")
        _ = self.commit("d.txt", "clean\n")
        _ = self.git("merge", "--quiet", "--no-ff", "--no-verify", "-m", "chore: merge", "side")
        result = self.push_check(self.line("main", "refs/heads/main", before))
        self.assert_refused(result, "IP address")

    def test_several_refs_in_one_push_are_all_checked(self) -> None:
        self.publish("main")
        _ = self.git("checkout", "--quiet", "-b", "one")
        _ = self.commit("b.txt", "clean\n")
        _ = self.git("checkout", "--quiet", "-b", "two", "main")
        _ = self.commit("c.txt", f"server at {PRIVATE_NETWORK_ADDRESS}\n")
        stdin = self.line("one", "refs/heads/one") + self.line("two", "refs/heads/two")
        self.assert_refused(self.push_check(stdin), "IP address")

    def test_an_unreadable_line_refuses_the_push(self) -> None:
        sha = self.git("rev-parse", "main")
        for stdin in (
            "garbage\n",
            f"main {sha} refs/heads/main\n",
            f"main {sha[:10]} refs/heads/main {self.zero}\n",
            f"main {sha} refs/heads/main {self.zero} extra\n",
            f"main {sha}  refs/heads/main {self.zero}\n",
            "\n",
        ):
            with self.subTest(stdin=stdin):
                result = self.push_check(stdin)
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertIn("privacy check cannot run", result.stderr)

    def test_a_missing_private_terms_file_refuses_the_push(self) -> None:
        Path(self.environment[privacy_check.PRIVATE_TERMS_ENV]).unlink()
        result = self.push_check(self.line("main", "refs/heads/main"))
        self.assertEqual(result.returncode, 2)
        self.assertIn("private terms file is missing", result.stderr)

    def test_a_failing_git_command_refuses_the_push(self) -> None:
        stdin = f"main {'2' * 40} refs/heads/main {self.zero}\n"
        result = self.push_check(stdin)
        self.assertEqual(result.returncode, 2, result.stderr)

    def test_the_hook_passes_the_remote_and_the_lines_to_the_check(self) -> None:
        hook = REPOSITORY_ROOT / "tools" / "githooks" / "pre-push"
        _ = self.commit("b.txt", f"server at {PRIVATE_NETWORK_ADDRESS}\n")
        result = subprocess.run(
            [str(hook), "origin", str(self.remote)],
            cwd=self.work_tree,
            env=self.environment,
            input=self.line("main", "refs/heads/main"),
            capture_output=True,
            encoding="utf-8",
            check=False,
        )
        self.assertEqual(result.returncode, 1, result.stderr)


if __name__ == "__main__":
    _ = unittest.main()
