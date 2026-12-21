# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests for the check that keeps the code owners file and the protected paths in step."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tools.codeowners import check, owned_pattern, protected_globs

REPOSITORY_ROOT = Path(__file__).resolve().parent.parent.parent
OWNER = "@maintainer"


LIST = ".claude/protected-paths.json"


def listed(*groups: list[str]) -> str:
    """Return a list of protected paths with the given groups of globs."""
    return json.dumps({"groups": [{"paths": paths, "note": "A note."} for paths in groups]})


def findings(globs: list[str], *lines: str) -> list[str]:
    return [finding.render() for finding in check(globs, lines)]


class ProtectedPaths(unittest.TestCase):
    def test_the_protected_paths_are_the_paths_of_every_group(self) -> None:
        text = listed(["/Makefile"], ["/tools/**", "/Makefile"])
        self.assertEqual(protected_globs([text]), ["/Makefile", "/tools/**"])

    def test_a_path_that_one_of_the_lists_names_is_protected(self) -> None:
        committed = listed(["/Makefile", "/tools/**"])
        relaxed = listed()
        extended = listed(["/Makefile"], ["/deploy/**"])
        self.assertEqual(protected_globs([committed, relaxed]), ["/Makefile", "/tools/**"])
        self.assertEqual(
            protected_globs([committed, extended]), ["/Makefile", "/tools/**", "/deploy/**"]
        )

    def test_a_list_without_groups_protects_nothing(self) -> None:
        self.assertEqual(protected_globs(["{}"]), [])

    def test_a_directory_is_owned_by_its_name_with_a_slash(self) -> None:
        self.assertEqual(owned_pattern("/tools/**"), "/tools/")
        self.assertEqual(owned_pattern("/server/*/tests/contract/**"), "/server/*/tests/contract/")

    def test_a_file_is_owned_by_its_glob(self) -> None:
        self.assertEqual(owned_pattern("/Makefile"), "/Makefile")
        self.assertEqual(owned_pattern("**/pyproject.toml"), "**/pyproject.toml")


class CodeOwners(unittest.TestCase):
    def test_a_line_for_each_protected_path_passes(self) -> None:
        self.assertEqual(
            findings(
                ["/Makefile", "/tools/**"],
                "# The protected paths.",
                "",
                f"/Makefile {OWNER}",
                f"/tools/   {OWNER} @second",
            ),
            [],
        )

    def test_a_protected_path_without_a_line_is_reported(self) -> None:
        self.assertEqual(
            findings(["/Makefile", "/tools/**"], f"/Makefile {OWNER}"),
            [
                (
                    ".github/CODEOWNERS:1: the protected path /tools/** has no line; add"
                    ' "/tools/" with its owner'
                )
            ],
        )

    def test_a_line_that_names_no_protected_path_is_reported(self) -> None:
        self.assertEqual(
            findings(["/Makefile"], f"/Makefile {OWNER}", f"/deploy/ {OWNER}"),
            [
                (
                    ".github/CODEOWNERS:2: /deploy/ is no protected path; add"
                    ' "/deploy/**" to a group of .claude/protected-paths.json,'
                    " or remove the line"
                )
            ],
        )

    def test_a_line_without_an_owner_is_reported(self) -> None:
        self.assertEqual(
            findings(["/Makefile"], "/Makefile"),
            [".github/CODEOWNERS:1: /Makefile has no owner; name one after the path"],
        )

    def test_an_owner_is_a_name_that_starts_with_an_at_sign(self) -> None:
        self.assertEqual(
            findings(["/Makefile"], "/Makefile maintainer"),
            [".github/CODEOWNERS:1: /Makefile has no owner; name one after the path"],
        )

    def test_a_path_that_is_named_twice_is_reported(self) -> None:
        self.assertEqual(
            findings(["/Makefile"], f"/Makefile {OWNER}", f"/Makefile {OWNER}"),
            [".github/CODEOWNERS:2: /Makefile is already named on line 1"],
        )

    def test_a_missing_file_lacks_every_protected_path(self) -> None:
        self.assertEqual(len(findings(["/Makefile", "/tools/**"])), 2)


class CommandLine(unittest.TestCase):
    """The check as `make lint` runs it, in a temporary repository."""

    work_tree: Path
    environment: dict[str, str]

    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.work_tree = Path(directory.name)
        self.environment = {
            "PATH": os.environ["PATH"],
            "HOME": directory.name,
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_AUTHOR_NAME": "Contributor",
            "GIT_AUTHOR_EMAIL": "contributor@example.com",
            "GIT_COMMITTER_NAME": "Contributor",
            "GIT_COMMITTER_EMAIL": "contributor@example.com",
            "PYTHONPATH": str(REPOSITORY_ROOT),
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

    def write(self, name: str, content: str) -> None:
        path = self.work_tree / name
        path.parent.mkdir(parents=True, exist_ok=True)
        _ = path.write_text(content, encoding="utf-8")

    def commit(self) -> None:
        self.git("add", "--all")
        self.git("commit", "--quiet", "--message", "change")

    def check(self) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-m", "tools.codeowners"],
            cwd=self.work_tree,
            env=self.environment,
            capture_output=True,
            encoding="utf-8",
            check=False,
        )

    def test_files_that_are_in_step_pass_before_the_first_commit(self) -> None:
        self.write(LIST, listed(["/Makefile", "/tools/**"]))
        self.write(".github/CODEOWNERS", f"/Makefile {OWNER}\n/tools/ {OWNER}\n")
        result = self.check()
        self.assertEqual((result.returncode, result.stderr), (0, ""))

    def test_a_new_protected_path_is_checked_before_it_is_committed(self) -> None:
        self.write(LIST, listed(["/Makefile"]))
        self.write(".github/CODEOWNERS", f"/Makefile {OWNER}\n")
        self.commit()
        self.write(LIST, listed(["/Makefile"], ["/deploy/**"]))
        result = self.check()
        self.assertEqual(result.returncode, 1)
        self.assertIn("the protected path /deploy/** has no line", result.stderr)
        self.write(".github/CODEOWNERS", f"/Makefile {OWNER}\n/deploy/ {OWNER}\n")
        self.assertEqual(self.check().returncode, 0)

    def test_a_session_that_relaxes_its_list_unprotects_nothing(self) -> None:
        self.write(LIST, listed(["/Makefile"]))
        self.write(".github/CODEOWNERS", f"/Makefile {OWNER}\n")
        self.commit()
        self.write(LIST, listed())
        self.assertEqual(self.check().returncode, 0)
        self.write(".github/CODEOWNERS", "")
        self.assertEqual(self.check().returncode, 1)

    def test_the_removal_of_a_protected_path_passes_once_it_is_committed(self) -> None:
        self.write(LIST, listed(["/Makefile", "/tools/**"]))
        self.write(".github/CODEOWNERS", f"/Makefile {OWNER}\n/tools/ {OWNER}\n")
        self.commit()
        self.write(LIST, listed(["/Makefile"]))
        self.write(".github/CODEOWNERS", f"/Makefile {OWNER}\n")
        self.assertEqual(self.check().returncode, 1)
        self.commit()
        self.assertEqual(self.check().returncode, 0)

    def test_a_committed_list_that_git_cannot_read_stops_the_check(self) -> None:
        self.write(LIST, listed(["/Makefile"]))
        self.write(".github/CODEOWNERS", f"/Makefile {OWNER}\n")
        self.commit()
        identifier = subprocess.run(
            ["git", "rev-parse", f"HEAD:{LIST}"],
            cwd=self.work_tree,
            env=self.environment,
            check=True,
            capture_output=True,
            encoding="utf-8",
        ).stdout.strip()
        (self.work_tree / ".git" / "objects" / identifier[:2] / identifier[2:]).unlink()
        self.write(LIST, listed())
        self.write(".github/CODEOWNERS", "")
        result = self.check()
        self.assertEqual(result.returncode, 2)
        self.assertIn("the code owners check cannot run", result.stderr)

    def test_a_list_that_is_no_json_stops_the_check(self) -> None:
        self.write(LIST, "{")
        result = self.check()
        self.assertEqual(result.returncode, 2)
        self.assertIn("the code owners check cannot run", result.stderr)


if __name__ == "__main__":
    _ = unittest.main()
