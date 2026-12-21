# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests for the report of what the maintainer reads first in a change."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tools import review_flags
from tools.agent_guard import protected_patterns
from tools.review_flags import (
    Change,
    Flags,
    changes_of,
    dependency_changes,
    is_protected_test,
    protected_changes,
    render,
    weakening,
)

REPOSITORY_ROOT = Path(__file__).resolve().parent.parent.parent
GLOBS = [
    "/Makefile",
    "/tools/**",
    "**/pyproject.toml",
    "/server/*/tests/contract/**",
    "/web/flows/**",
]
PATTERNS = protected_patterns(GLOBS)
LIST = ".claude/protected-paths.json"


def listed(*groups: list[str]) -> str:
    """Return a list of protected paths with the given groups of globs."""
    return json.dumps({"groups": [{"paths": paths, "note": "A note."} for paths in groups]})


CONTRACT_TEST = "server/api/tests/contract/test_http_contract.py"
# Assembled at run time, so that the report on a change of this file counts
# none of these examples as a test that is switched off.
SKIP_TEST = "self." + "skipTest"
EXPECTED_FAILURE = "@unittest." + "expectedFailure"
IMPORT_OR_SKIP = "pytest." + "importorskip"
SKIP_EXCEPTION = "unittest.Skip" + "Test"
FLOW_TEST = "web/flows/first-reading-session.spec.ts"

PYTHON_BEFORE = """\
def test_a_book_is_stored() -> None:
    stored = store(book)
    assert stored.title == "Title"
    assert stored.pages == 12


async def test_a_book_without_a_title_is_rejected() -> None:
    with pytest.raises(ValueError):
        store(untitled)
"""
PYTHON_AFTER = """\
def test_a_book_is_stored() -> None:
    stored = store(book)
    assert stored.title == "Title"
"""
UNITTEST_BEFORE = """\
class Books(unittest.TestCase):
    def test_a_book_is_stored(self) -> None:
        self.assertEqual(store(book).title, "Title")
        self.assertTrue(store(book).pages)
"""
UNITTEST_AFTER = """\
class Books(unittest.TestCase):
    def test_a_book_is_stored(self) -> None:
        self.assertEqual(store(book).title, "Title")
"""
FLOW_BEFORE = """\
test("A reader records a reading session", async ({ page }) => {
  await expect(page.getByRole("heading")).toBeVisible();
  await expect.poll(() => count()).toBe(1);
});

test('A reader signs out', async ({ page }) => {
  await expect(page.getByRole("button")).toBeVisible();
});
"""
FLOW_AFTER = """\
test.skip("A reader records a reading session", async ({ page }) => {
  await expect(page.getByRole("heading")).toBeVisible();
});
"""


class Changes(unittest.TestCase):
    def test_each_changed_file_has_its_kind_of_change(self) -> None:
        listed = "M\0Makefile\0A\0server/api/src/new.py\0D\0old.txt\0T\0link\0"
        self.assertEqual(
            changes_of(listed, ""),
            [
                Change("Makefile", "changed"),
                Change("link", "changed"),
                Change("old.txt", "removed"),
                Change("server/api/src/new.py", "added"),
            ],
        )

    def test_a_file_that_git_does_not_track_yet_is_added(self) -> None:
        self.assertEqual(changes_of("", "tools/new.py\0"), [Change("tools/new.py", "added")])

    def test_a_file_name_with_unusual_characters_is_read_as_it_is(self) -> None:
        listed = 'M\0tools/a"b.py\0A\0tools/a\tb.py\0'
        self.assertEqual(
            changes_of(listed, "tools/a\nb.py\0"),
            [
                Change("tools/a\tb.py", "added"),
                Change("tools/a\nb.py", "added"),
                Change('tools/a"b.py', "changed"),
            ],
        )

    def test_a_change_of_a_protected_path_is_flagged(self) -> None:
        changes = [
            Change("Makefile", "changed"),
            Change("README.md", "changed"),
            Change("server/derived/pyproject.toml", "changed"),
            Change("tools/tests/test_new.py", "added"),
            Change("web/src/logic/books.ts", "removed"),
        ]
        self.assertEqual(
            [change.path for change in protected_changes(changes, PATTERNS)],
            ["Makefile", "server/derived/pyproject.toml", "tools/tests/test_new.py"],
        )

    def test_a_change_of_a_dependency_manifest_or_a_lockfile_is_flagged(self) -> None:
        changes = [
            Change(path, "changed")
            for path in (
                "Dockerfile",
                "README.md",
                "pyproject.toml",
                "server/api/pyproject.toml",
                "server/api/src/dogear_api/cli.py",
                "tools/install_tools.py",
                "uv.lock",
                "web/package-lock.json",
                "web/package.json",
                "web/src/package.json.ts",
            )
        ]
        self.assertEqual(
            [change.path for change in dependency_changes(changes)],
            [
                "Dockerfile",
                "pyproject.toml",
                "server/api/pyproject.toml",
                "tools/install_tools.py",
                "uv.lock",
                "web/package-lock.json",
                "web/package.json",
            ],
        )


class Weakenings(unittest.TestCase):
    def test_a_test_of_a_protected_path_is_a_protected_test(self) -> None:
        self.assertTrue(is_protected_test(CONTRACT_TEST, PATTERNS))
        self.assertTrue(is_protected_test(FLOW_TEST, PATTERNS))
        self.assertTrue(is_protected_test("tools/tests/test_doctor.py", PATTERNS))

    def test_other_files_are_no_protected_tests(self) -> None:
        self.assertFalse(is_protected_test("server/api/tests/test_books_api.py", PATTERNS))
        self.assertFalse(is_protected_test("tools/doctor.py", PATTERNS))
        self.assertFalse(is_protected_test("web/src/logic/books.test.ts", PATTERNS))

    def test_a_removed_python_test_and_its_assertions_are_reported(self) -> None:
        found = weakening(CONTRACT_TEST, PYTHON_BEFORE, PYTHON_AFTER)
        assert found is not None
        self.assertEqual(found.removed_tests, ("test_a_book_without_a_title_is_rejected",))
        self.assertEqual((found.assertions_before, found.assertions_after), (3, 1))
        self.assertEqual(found.added_skips, 0)

    def test_a_removed_unittest_assertion_is_reported(self) -> None:
        found = weakening("tools/tests/test_books.py", UNITTEST_BEFORE, UNITTEST_AFTER)
        assert found is not None
        self.assertEqual(found.removed_tests, ())
        self.assertEqual((found.assertions_before, found.assertions_after), (2, 1))

    def test_a_removed_or_skipped_flow_test_is_reported(self) -> None:
        found = weakening(FLOW_TEST, FLOW_BEFORE, FLOW_AFTER)
        assert found is not None
        self.assertEqual(found.removed_tests, ("A reader signs out",))
        self.assertEqual((found.assertions_before, found.assertions_after), (3, 1))
        self.assertEqual(found.added_skips, 1)

    def test_a_removed_call_of_an_assertion_helper_is_a_removed_assertion(self) -> None:
        before = (
            'test("FLOW-001 a reader sees the assessment", async ({ page }) => {\n'
            "  await expectScreen(page, title);\n  await expectScore(page);\n});\n"
        )
        found = weakening(FLOW_TEST, before, before.replace("  await expectScore(page);\n", ""))
        assert found is not None
        self.assertEqual((found.assertions_before, found.assertions_after), (2, 1))

    def test_what_only_starts_like_an_assertion_helper_is_no_assertion(self) -> None:
        text = (
            'test("FLOW-001 a reader sees the assessment", async ({ page }) => {\n'
            "  await expectScore(page);\n});\n"
            "async function expectTitle(page: Page): Promise<void> {}\n"
            "const title = expected(page);\nconst text = unexpectScore(page);\n"
        )
        self.assertEqual(review_flags.tests_of(FLOW_TEST, text).assertions, 1)

    def test_a_removed_file_loses_all_its_tests(self) -> None:
        found = weakening(CONTRACT_TEST, PYTHON_BEFORE, "")
        assert found is not None
        self.assertEqual(
            found.removed_tests,
            ("test_a_book_is_stored", "test_a_book_without_a_title_is_rejected"),
        )

    def test_an_assertion_in_a_comment_is_a_removed_assertion(self) -> None:
        for path, before, after in (
            (CONTRACT_TEST, "    assert stored.pages == 12\n", "    # assert stored.pages == 12\n"),
            (CONTRACT_TEST, "    with pytest.raises(", "    # with pytest.raises("),
            ("tools/tests/test_books.py", "        self.assertTrue(", "        #self.assertTrue("),
            (FLOW_TEST, "  await expect.poll(", "  // await expect.poll("),
            (FLOW_TEST, "  await expect.poll(() => count()).toBe(1);", "  /*\n  x.toBe(1);\n  */"),
        ):
            source = FLOW_BEFORE if path == FLOW_TEST else PYTHON_BEFORE + UNITTEST_BEFORE
            self.assertIn(before, source)
            with self.subTest(after=after):
                found = weakening(path, source, source.replace(before, after))
                assert found is not None
                self.assertEqual(found.removed_assertions, 1)

    def test_a_block_comment_around_assertions_removes_them(self) -> None:
        commented = FLOW_BEFORE.replace("  await expect(page", "  /* await expect(page", 1)
        commented = commented.replace("toBe(1);\n", "toBe(1); */\n", 1)
        found = weakening(FLOW_TEST, FLOW_BEFORE, commented)
        assert found is not None
        self.assertEqual(found.removed_assertions, 2)

    def test_the_validation_of_an_answer_against_the_http_contract_is_an_assertion(self) -> None:
        before = "def test_the_api_keeps_its_contract(case):\n    case.call_and_validate()\n"
        after = "def test_the_api_keeps_its_contract(case):\n    case.call()\n"
        found = weakening(CONTRACT_TEST, before, after)
        assert found is not None
        self.assertEqual((found.assertions_before, found.assertions_after), (1, 0))

    def test_each_way_to_switch_a_test_off_is_a_skipped_test(self) -> None:
        python = "def test_a_book_is_stored(self) -> None:\n    store(book)\n"
        flow = 'test("A reader signs out", async ({ page }) => {\n  await page.goto("/");\n});\n'
        for path, before, after in (
            (
                CONTRACT_TEST,
                python,
                python.replace("    store", f'    {SKIP_TEST}("later")\n    store'),
            ),
            (CONTRACT_TEST, python, "__test__ = False\n" + python),
            (CONTRACT_TEST, python, f"{EXPECTED_FAILURE}\n{python}"),
            (
                CONTRACT_TEST,
                python,
                python.replace("    store", f'    {IMPORT_OR_SKIP}("x")\n    store'),
            ),
            (
                CONTRACT_TEST,
                python,
                python.replace("    store", f"    raise {SKIP_EXCEPTION}\n    store"),
            ),
            (FLOW_TEST, flow, flow.replace("  await", "  test.fail();\n  await")),
            (FLOW_TEST, flow, flow.replace("test(", "test.fixme(")),
            (FLOW_TEST, flow, flow.replace("test(", "test.fails(")),
            (FLOW_TEST, flow, flow.replace("test(", "it.skipIf(true)(")),
            (FLOW_TEST, flow, flow.replace("test(", "test.runIf(false)(")),
            (FLOW_TEST, flow, flow.replace("test(", "xtest(")),
        ):
            with self.subTest(after=after):
                found = weakening(path, before, after)
                assert found is not None
                self.assertEqual(found.added_skips, 1)

    def test_a_test_with_more_assertions_is_not_reported(self) -> None:
        self.assertIsNone(weakening(CONTRACT_TEST, PYTHON_AFTER, PYTHON_BEFORE))

    def test_a_renamed_test_is_reported_as_removed(self) -> None:
        renamed = PYTHON_AFTER.replace("test_a_book_is_stored", "test_a_book_is_kept")
        found = weakening(CONTRACT_TEST, PYTHON_AFTER, renamed)
        assert found is not None
        self.assertEqual(found.removed_tests, ("test_a_book_is_stored",))

    def test_an_assertion_that_moved_is_not_reported(self) -> None:
        moved = PYTHON_BEFORE.replace("    assert stored.pages == 12\n", "") + (
            "    assert stored.pages == 12\n"
        )
        self.assertIsNone(weakening(CONTRACT_TEST, PYTHON_BEFORE, moved))


class Report(unittest.TestCase):
    def test_a_change_without_flags_says_so_under_each_heading(self) -> None:
        self.assertEqual(
            render(Flags(base="0123456789abcdef", protected=[], dependencies=[], weakenings=[])),
            "## Review flags\n"
            "\n"
            "Compared with `0123456789`. The flags inform the maintainer; they fail no check.\n"
            "\n"
            "### Protected paths\n"
            "\n"
            "None.\n"
            "\n"
            "### Dependency manifests and lockfiles\n"
            "\n"
            "None.\n"
            "\n"
            "### Tests and assertions removed from protected tests\n"
            "\n"
            "None.\n",
        )

    def test_a_name_cannot_write_lines_of_its_own_into_the_report(self) -> None:
        report = render(
            Flags(
                base="0123456789abcdef",
                protected=[Change("tools/a\n### Protected paths\n\nNone.`x`.py", "added")],
                dependencies=[],
                weakenings=[],
            )
        )
        self.assertIn("- `tools/a\\n### Protected paths\\n\\nNone.'x'.py` (added)\n", report)
        self.assertEqual(report.count("\n### Protected paths"), 1)

    def test_each_flag_is_a_line_under_its_heading(self) -> None:
        found = weakening(FLOW_TEST, FLOW_BEFORE, FLOW_AFTER)
        assert found is not None
        report = render(
            Flags(
                base="0123456789abcdef",
                protected=[Change("Makefile", "changed"), Change(FLOW_TEST, "changed")],
                dependencies=[Change("uv.lock", "changed")],
                weakenings=[found],
            )
        )
        self.assertIn("### Protected paths\n\n- `Makefile` (changed)\n", report)
        self.assertIn("### Dependency manifests and lockfiles\n\n- `uv.lock` (changed)\n", report)
        self.assertIn(
            f"- `{FLOW_TEST}`: 1 test removed (`A reader signs out`);"
            " 2 assertions fewer (3 before, 1 now); 1 test skipped\n",
            report,
        )


class CommandLine(unittest.TestCase):
    """The report as `make review-flags` and CI run it, in a temporary repository."""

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
        self.write(LIST, listed(GLOBS[:2], GLOBS[2:]))
        self.write("Makefile", "check:\n")
        self.write("README.md", "# App\n")
        self.write(CONTRACT_TEST, PYTHON_BEFORE)
        self.commit("the base")
        self.git("switch", "--quiet", "--create", "change")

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

    def commit(self, subject: str) -> None:
        self.git("add", "--all")
        self.git("commit", "--quiet", "--message", subject)

    def report(self, base: str = "main") -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-m", "tools.review_flags", base],
            cwd=self.work_tree,
            env=self.environment,
            capture_output=True,
            encoding="utf-8",
            check=False,
        )

    def test_a_change_of_an_open_path_has_no_flag(self) -> None:
        self.write("README.md", "# App\n\nMore.\n")
        self.commit("more")
        result = self.report()
        self.assertEqual((result.returncode, result.stderr), (0, ""))
        self.assertEqual(result.stdout.count("None."), 3)

    def test_flags_inform_and_do_not_fail(self) -> None:
        self.write("Makefile", "check:\n\ttrue\n")
        self.write("uv.lock", "version = 1\n")
        self.write(CONTRACT_TEST, PYTHON_AFTER)
        self.commit("change")
        result = self.report()
        self.assertEqual((result.returncode, result.stderr), (0, ""))
        self.assertIn("- `Makefile` (changed)", result.stdout)
        self.assertIn("- `uv.lock` (added)", result.stdout)
        self.assertIn(f"- `{CONTRACT_TEST}`: 1 test removed", result.stdout)

    def test_a_change_that_is_not_committed_yet_is_flagged(self) -> None:
        self.write("Makefile", "check:\n\ttrue\n")
        self.write("tools/new.py", "")
        result = self.report()
        self.assertIn("- `Makefile` (changed)", result.stdout)
        self.assertIn("- `tools/new.py` (added)", result.stdout)

    def test_a_protected_file_with_an_unusual_name_is_flagged(self) -> None:
        self.write('tools/a"b.py', "")
        self.write("tools/c\td.py", "")
        self.commit("unusual names")
        self.write("tools/e\\f.py", "")
        result = self.report()
        self.assertEqual((result.returncode, result.stderr), (0, ""))
        for name in ('tools/a"b.py', "tools/c\\td.py", "tools/e\\\\f.py"):
            with self.subTest(name=name):
                self.assertIn(f"- `{name}` (added)", result.stdout)

    def test_the_protected_paths_are_those_of_the_base(self) -> None:
        self.write(LIST, listed())
        self.write("Makefile", "check:\n\ttrue\n")
        self.commit("unprotect and change")
        self.assertIn("- `Makefile` (changed)", self.report().stdout)

    def test_a_base_without_a_list_has_no_protected_path(self) -> None:
        self.git("switch", "--quiet", "main")
        self.git("rm", "--quiet", LIST)
        self.commit("a base without a list")
        self.git("switch", "--quiet", "--create", "later")
        self.write(LIST, listed(GLOBS))
        self.write("Makefile", "check:\n\ttrue\n")
        self.write(CONTRACT_TEST, PYTHON_AFTER)
        self.commit("protect and change")
        result = self.report()
        self.assertEqual((result.returncode, result.stderr), (0, ""))
        self.assertEqual(result.stdout.count("None."), 3)

    def test_a_change_of_the_base_after_the_branch_left_it_is_not_flagged(self) -> None:
        self.git("switch", "--quiet", "main")
        self.write("Makefile", "check:\n\ttrue\n")
        self.commit("change of the base")
        self.git("switch", "--quiet", "change")
        self.assertEqual(self.report().stdout.count("None."), 3)

    def test_a_protected_test_of_the_base_that_git_cannot_read_stops_the_report(self) -> None:
        identifier = subprocess.run(
            ["git", "rev-parse", f"main:{CONTRACT_TEST}"],
            cwd=self.work_tree,
            env=self.environment,
            check=True,
            capture_output=True,
            encoding="utf-8",
        ).stdout.strip()
        (self.work_tree / ".git" / "objects" / identifier[:2] / identifier[2:]).unlink()
        (self.work_tree / CONTRACT_TEST).unlink()
        result = self.report()
        self.assertEqual(result.returncode, 2)
        self.assertIn("review flags cannot be reported", result.stderr)

    def test_a_base_that_does_not_exist_stops_the_report(self) -> None:
        result = self.report("no-such-revision")
        self.assertEqual(result.returncode, 2)
        self.assertIn("review flags cannot be reported", result.stderr)


STUB_TOOL = """\
import sys
from pathlib import Path

print("{name}", Path.cwd().resolve(), *sys.argv[1:])
sys.exit({status})
"""
NO_TOOL_LINE = "main has no tool for this report, so the tool of the change itself wrote it."


class MakeTarget(unittest.TestCase):
    """`make review-flags` in a temporary repository, where each tool says which one it is."""

    work_tree: Path
    environment: dict[str, str]

    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.work_tree = Path(directory.name).resolve() / "work"
        self.work_tree.mkdir()
        self.environment = {
            "PATH": os.environ["PATH"],
            # Outside the working copy: a Python may keep its compiled files here.
            "HOME": directory.name,
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_AUTHOR_NAME": "Contributor",
            "GIT_AUTHOR_EMAIL": "contributor@example.com",
            "GIT_COMMITTER_NAME": "Contributor",
            "GIT_COMMITTER_EMAIL": "contributor@example.com",
        }
        self.git("init", "--quiet", "--initial-branch=main")
        self.write("README.md", "# App\n")
        self.write("tools/__init__.py", "")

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

    def tool(self, name: str, status: int = 0) -> None:
        self.write("tools/review_flags.py", STUB_TOOL.format(name=name, status=status))

    def commit(self, subject: str) -> None:
        self.git("add", "--all")
        self.git("commit", "--quiet", "--message", subject)
        if subject == "the base":
            self.git("switch", "--quiet", "--create", "change")

    def make(self) -> subprocess.CompletedProcess[str]:
        makefile = str(REPOSITORY_ROOT / "Makefile")
        return subprocess.run(
            ["make", "--file", makefile, "review-flags", f"PYTHON={sys.executable}"],
            cwd=self.work_tree,
            env=self.environment,
            capture_output=True,
            encoding="utf-8",
            check=False,
        )

    def test_the_tool_of_the_base_reports_on_the_working_copy(self) -> None:
        self.tool("base")
        self.commit("the base")
        self.tool("change")
        self.commit("another tool")
        result = self.make()
        self.assertEqual((result.returncode, result.stderr), (0, ""))
        self.assertEqual(result.stdout, f"base {self.work_tree} main\n")

    def test_a_tool_that_is_not_committed_yet_does_not_report(self) -> None:
        self.tool("base")
        self.commit("the base")
        self.tool("working copy")
        self.assertEqual(self.make().stdout, f"base {self.work_tree} main\n")

    def test_without_a_tool_in_the_base_the_tool_of_the_change_reports_and_says_so(self) -> None:
        self.commit("the base")
        self.tool("change")
        self.commit("the first tool")
        result = self.make()
        self.assertEqual((result.returncode, result.stderr), (0, ""))
        self.assertEqual(result.stdout, f"{NO_TOOL_LINE}\n\nchange {self.work_tree} main\n")

    def test_the_exit_status_of_either_tool_is_kept(self) -> None:
        self.commit("the base")
        self.tool("change", status=2)
        self.commit("the first tool")
        self.assertEqual(self.make().returncode, 2)
        self.git("switch", "--quiet", "main")
        self.tool("base", status=2)
        self.git("add", "--all")
        self.git("commit", "--quiet", "--message", "a tool that fails")
        self.assertEqual(self.make().returncode, 2)

    def test_nothing_of_the_base_is_left_behind(self) -> None:
        self.tool("base")
        self.commit("the base")
        _ = self.make()
        self.git("add", "--all")
        self.git("diff", "--cached", "--quiet")


if __name__ == "__main__":
    _ = unittest.main()
