# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests for the lint of context files, requirements and domain vocabulary."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from tools.context_lint import lint, prose_lines

ROOT_CONTEXT = """# Example

An app.

@LANGUAGE.md

## Requirements

### SES-001 Summary after a session
When a reading session ends, the app shall ask the reader for a summary.
Rationale: recalling trains comprehension.
"""

LANGUAGE = """# Language

**Reader**: A child who reads books.
_Avoid_: student, pupil

**Reading session**: A timed period of reading.
_Avoid_: reading block
"""

IMPORT = "import pytest\n\n\n"
MARKER = "@pytest.mark.requirement"
TEST = "def test_summary_is_requested() -> None:\n    pass\n"


def marked_test(identifier: str) -> str:
    """A Python test that carries a requirement."""
    return f'{IMPORT}{MARKER}("{identifier}")\n{TEST}'


CARRYING_TEST = marked_test("SES-001")

CORE_FLOWS = "\n## Core flows\n\n- FLOW-001 A reader reads.\n"

RULE_FILE = ".claude/rules/python.md"
RULE = """---
paths:
  - "server/**/*.py"
---

# Python

Goal: new code follows the patterns of the reference feature.

- A test carries its requirement, as `server/tests/test_session.py` shows.
"""
SKILL_FILE = ".claude/skills/feature/SKILL.md"
DESCRIPTION = "description: Build a feature from an idea. Use when the person describes one.\n"
SKILL = f"""---
{DESCRIPTION}argument-hint: <idea>
---

# Feature

Goal: an idea becomes a finished change.

1. Write a test that carries the ID, as `server/tests/test_session.py` shows.
"""


def padded(text: str, words: int) -> str:
    """The text with filler words added, so that it holds exactly `words` words."""
    return text + "word " * (words - len(text.split())) + "\n"


FLOW_TEST = 'test("FLOW-001 a reader reads", () => {});\n'


class Lint(unittest.TestCase):
    """Each test writes a small repository and reads the findings of the lint."""

    root: Path

    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.write("CLAUDE.md", ROOT_CONTEXT)
        self.write("LANGUAGE.md", LANGUAGE)
        self.write("server/tests/test_session.py", CARRYING_TEST)

    def write(self, name: str, content: str) -> None:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        _ = path.write_text(content, encoding="utf-8")

    def findings(self) -> list[str]:
        paths = sorted(
            path.relative_to(self.root).as_posix()
            for path in self.root.rglob("*")
            if path.is_file()
        )
        return [finding.render() for finding in lint(self.root, paths)]

    def assert_one_finding(self, expected: str) -> None:
        findings = self.findings()
        self.assertEqual(len(findings), 1, findings)
        self.assertIn(expected, findings[0])

    def test_consistent_repository_has_no_findings(self) -> None:
        self.assertEqual(self.findings(), [])

    def test_python_file_that_does_not_parse_is_rejected(self) -> None:
        self.write("server/tests/test_book.py", "def test_a_book_is_stored(:\n    pass\n")
        self.assert_one_finding("server/tests/test_book.py:1: is no Python that parses")

    # --- Sections and size ---------------------------------------------------

    def test_heading_outside_the_allowed_sections_is_rejected(self) -> None:
        self.write("CLAUDE.md", ROOT_CONTEXT + "\n## Status\n\nHalf done.\n")
        self.assert_one_finding('CLAUDE.md:13: section "Status" is not allowed')

    def test_root_only_section_is_rejected_in_a_nested_file(self) -> None:
        self.write("server/CLAUDE.md", "# Server\n\nServes.\n\n## Working rules\n\n- Rule.\n")
        self.assert_one_finding('server/CLAUDE.md:5: section "Working rules" is not allowed')

    def test_file_over_its_prose_budget_is_rejected_at_the_line_that_passes_it(self) -> None:
        self.write("server/CLAUDE.md", "# Server\n\n" + "word " * 298 + "\n")
        self.assertEqual(self.findings(), [])
        self.write("server/CLAUDE.md", "# Server\n\n" + "word " * 299 + "\n")
        self.assert_one_finding(
            "server/CLAUDE.md:3: 301 words outside requirements; the budget is 300"
        )

    def test_prose_budget_counts_words_whatever_the_line_breaks(self) -> None:
        one_line = "# Server\n\n" + "word " * 298 + "\n"
        one_per_line = "# Server\n\n" + "word\n" * 298
        self.write("server/CLAUDE.md", one_line)
        self.assertEqual(self.findings(), [])
        self.write("server/CLAUDE.md", one_per_line)
        self.assertEqual(self.findings(), [])
        self.write("server/CLAUDE.md", one_per_line + "word\n")
        self.assert_one_finding("server/CLAUDE.md:301: 301 words outside requirements")

    def test_requirements_do_not_count_against_the_prose_budget(self) -> None:
        requirement = (
            "### SES-001 Summary after a session\n"
            "When a reading session ends, the app shall ask the reader for a summary.\n"
            "Rationale: recalling trains comprehension.\n"
        )
        self.write(
            "server/CLAUDE.md",
            "# Server\n\n" + "word " * 296 + "\n\n## Requirements\n\n" + requirement * 30,
        )
        self.assertEqual([finding for finding in self.findings() if "words outside" in finding], [])

    def test_root_file_holds_more_prose_than_a_nested_file(self) -> None:
        self.write("CLAUDE.md", ROOT_CONTEXT + "\n## Decisions\n\n" + "word " * 580 + "\n")
        self.assertEqual(self.findings(), [])
        self.write("CLAUDE.md", ROOT_CONTEXT + "\n## Decisions\n\n" + "word " * 600 + "\n")
        self.assert_one_finding("CLAUDE.md:")
        self.assertIn("the budget is 600", self.findings()[0])

    def test_root_file_budget_is_exact(self) -> None:
        base = sum(len(line.split()) for _, line in prose_lines(ROOT_CONTEXT.splitlines())) + 2
        self.write("CLAUDE.md", ROOT_CONTEXT + "\n## Decisions\n\n" + "word " * (600 - base) + "\n")
        self.assertEqual(self.findings(), [])
        self.write("CLAUDE.md", ROOT_CONTEXT + "\n## Decisions\n\n" + "word " * (601 - base) + "\n")
        self.assertIn("601 words outside requirements; the budget is 600", self.findings()[0])

    def test_a_requirement_heading_in_a_code_block_or_outside_requirements_hides_no_words(
        self,
    ) -> None:
        example = "```\n### SES-009 Example\n```\n"
        self.write("server/CLAUDE.md", "# Server\n\n" + example + "word " * 300 + "\n")
        self.assertIn("words outside requirements", self.findings()[0])
        self.write(RULE_FILE, RULE + "### SES-009 A heading\n" + "word " * 400 + "\n")
        self.assertIn("words outside requirements", self.findings()[0])

    def test_statement_over_its_bound_is_rejected_at_its_heading(self) -> None:
        sentence = "When a reading session ends, the app shall ask the reader"
        within = f"{sentence} {'word ' * 49}".strip()
        self.assertEqual(len(within.split()), 60)
        original = "When a reading session ends, the app shall ask the reader for a summary."
        self.write("CLAUDE.md", ROOT_CONTEXT.replace(original, within))
        self.assertEqual(self.findings(), [])
        self.write("CLAUDE.md", ROOT_CONTEXT.replace(original, within + " word"))
        self.assert_one_finding(
            "CLAUDE.md:9: SES-001: statement of 61 words; at most 60. Split it into requirements."
        )

    def test_rationale_over_its_bound_is_rejected_at_its_heading(self) -> None:
        within = "Rationale: " + "word " * 39
        self.write(
            "CLAUDE.md",
            ROOT_CONTEXT.replace("Rationale: recalling trains comprehension.", within.strip()),
        )
        self.assertEqual(self.findings(), [])
        self.write(
            "CLAUDE.md",
            ROOT_CONTEXT.replace("Rationale: recalling trains comprehension.", within + "word"),
        )
        self.assert_one_finding(
            "CLAUDE.md:9: SES-001: rationale of 41 words; at most 40. Shorten it."
        )

    def test_term_over_its_bound_is_rejected_at_its_line(self) -> None:
        self.write("LANGUAGE.md", LANGUAGE + "\n**Passage**: " + "word " * 49 + "\n")
        self.assertEqual(self.findings(), [])
        self.write("LANGUAGE.md", LANGUAGE + "\n**Passage**: " + "word " * 50 + "\n")
        self.assert_one_finding("LANGUAGE.md:9: Passage: term of 51 words; at most 50")

    def test_language_prose_over_its_budget_is_rejected(self) -> None:
        self.write(
            "LANGUAGE.md", "# Language\n\n" + "word " * 118 + "\n\n" + LANGUAGE.split("\n\n", 1)[1]
        )
        self.assertEqual(self.findings(), [])
        self.write(
            "LANGUAGE.md", "# Language\n\n" + "word " * 119 + "\n\n" + LANGUAGE.split("\n\n", 1)[1]
        )
        self.assert_one_finding("LANGUAGE.md:3: 121 words outside the terms; the budget is 120")

    def test_heading_inside_a_code_block_is_not_a_section(self) -> None:
        self.write("CLAUDE.md", ROOT_CONTEXT + "\n## Decisions\n\n```\n## Status\n```\n")
        self.assertEqual(self.findings(), [])

    # --- Requirements --------------------------------------------------------

    def test_requirement_without_an_identifier_is_rejected(self) -> None:
        self.write("CLAUDE.md", ROOT_CONTEXT.replace("### SES-001 Summary", "### Summary"))
        findings = self.findings()
        self.assertTrue(any("heading needs an ID" in finding for finding in findings), findings)

    def test_requirement_without_a_rationale_is_rejected(self) -> None:
        self.write(
            "CLAUDE.md", ROOT_CONTEXT.replace("Rationale: recalling trains comprehension.\n", "")
        )
        self.assert_one_finding("CLAUDE.md:9: SES-001 has no line that starts with")

    def test_statement_that_follows_no_ears_pattern_is_rejected(self) -> None:
        self.write(
            "CLAUDE.md",
            ROOT_CONTEXT.replace(
                "When a reading session ends, the app shall ask the reader for a summary.",
                "The reader should write a summary after reading.",
            ),
        )
        self.assert_one_finding("CLAUDE.md:9: SES-001 is not an EARS statement")

    def test_every_ears_pattern_is_accepted(self) -> None:
        statements = [
            "The app shall store every summary.",
            "While a reading session runs, the app shall show the elapsed time.",
            "Where a parent account exists, the app shall show the parent a report.",
            "If the worker fails, then the core server shall keep the job pending.",
        ]
        requirements = "".join(
            f"\n### SES-{number:03} Example\n{statement}\nRationale: an example.\n"
            for number, statement in enumerate(statements, start=2)
        )
        tests = "".join(marked_test(f"SES-{number:03}") for number in range(2, 6))
        self.write("CLAUDE.md", ROOT_CONTEXT + requirements)
        self.write("server/tests/test_more.py", tests)
        self.assertEqual(self.findings(), [])

    def test_identifier_used_twice_is_rejected(self) -> None:
        self.write(
            "server/CLAUDE.md",
            "# Server\n\nServes.\n\n## Requirements\n\n### SES-001 Again\n"
            "The app shall store every summary.\nRationale: durability.\n",
        )
        self.assert_one_finding("server/CLAUDE.md:7: SES-001 is already defined in CLAUDE.md")

    # --- Binding of requirements to tests ------------------------------------

    def test_requirement_that_no_test_carries_is_rejected(self) -> None:
        self.write("server/tests/test_session.py", "def test_nothing() -> None:\n    pass\n")
        self.assert_one_finding("CLAUDE.md:9: no test carries SES-001")

    def test_identifier_in_a_test_without_a_requirement_is_rejected(self) -> None:
        self.write("server/tests/test_other.py", marked_test("SES-009"))
        self.assert_one_finding("server/tests/test_other.py:4: SES-009 is not defined in any")

    def test_only_the_marker_on_a_python_test_carries_a_requirement(self) -> None:
        marker = f'{MARKER}("SES-001")'
        for name, source in (
            ("a comment", f"# The requirement SES-001 is checked by hand.\n{TEST}"),
            ("a marker in a comment", f"# {marker}\n{TEST}"),
            ("a docstring", f'"""Tests for requirement SES-001."""\n{TEST}'),
            ("a string", f"{IMPORT}MARKER = '{marker}'\n{TEST}"),
            ("a marker on no test", f"{IMPORT}{marker}\ndef summary() -> None:\n    pass\n"),
            ("a marker of the module", f"{IMPORT}pytestmark = {marker[1:]}\n{TEST}"),
            ("a marker of another name", f'{IMPORT}{MARKER}s("SES-001")\n{TEST}'),
            ("a marker without the ID", f"{IMPORT}{MARKER}(SES)\n{TEST}"),
        ):
            with self.subTest(name):
                self.write("server/tests/test_session.py", source)
                self.assert_one_finding(
                    "CLAUDE.md:9: no test carries SES-001; put the marker"
                    f' {MARKER}("SES-001") on a Python test function itself'
                )

    def test_the_marker_carries_on_a_coroutine_a_method_and_beside_other_markers(self) -> None:
        marker = f'{MARKER}("SES-001")'
        method = "    def test_summary(self) -> None:\n        pass\n"
        for name, source in (
            ("a coroutine", f"{marker}\nasync def test_summary() -> None:\n    pass\n"),
            ("a method", f"class TestSummary:\n    {marker}\n{method}"),
            ("the second marker", f'@pytest.mark.parametrize("text", ["a"])\n{marker}\n{TEST}'),
        ):
            with self.subTest(name):
                self.write("server/tests/test_session.py", IMPORT + source)
                self.assertEqual(self.findings(), [])

    def test_identifier_in_a_typescript_test_title_carries_the_requirement(self) -> None:
        (self.root / "server/tests/test_session.py").unlink()
        self.write("web/src/session.test.ts", 'test("SES-001 asks for a summary", () => {});\n')
        self.assertEqual(self.findings(), [])

    def test_identifier_in_other_text_of_a_test_is_not_a_binding(self) -> None:
        self.write("server/tests/test_text.py", 'MESSAGE = "fix: timer\\n\\nRefs: SES-009"\n')
        self.assertEqual(self.findings(), [])

    def test_each_identifier_at_the_start_of_a_title_carries_its_requirement(self) -> None:
        second = (
            "\n### SES-002 Example\nThe app shall store every summary.\nRationale: an example.\n"
        )
        self.write("CLAUDE.md", ROOT_CONTEXT + second)
        self.assert_one_finding("CLAUDE.md:13: no test carries SES-002")
        self.write(
            "web/src/session.test.ts", 'test("SES-001 SES-002 asks and stores", () => {});\n'
        )
        self.assertEqual(self.findings(), [])

    def test_flow_test_carries_a_requirement(self) -> None:
        (self.root / "server/tests/test_session.py").unlink()
        self.write("web/flows/outage.spec.ts", 'test("SES-001 asks for a summary", () => {});\n')
        self.assertEqual(self.findings(), [])

    # --- Core flows ----------------------------------------------------------

    def test_core_flows_section_is_rejected_in_a_nested_file(self) -> None:
        self.write("web/CLAUDE.md", "# Web\n\nShows.\n" + CORE_FLOWS)
        self.write("web/flows/read.spec.ts", FLOW_TEST)
        self.assert_one_finding('web/CLAUDE.md:5: section "Core flows" is not allowed')

    def test_line_of_the_core_flows_section_is_an_identifier_and_a_sentence(self) -> None:
        self.write("web/flows/read.spec.ts", FLOW_TEST)
        for line in (
            "Readers read every day.",
            "- A reader reads.",
            "- SES-002 A reader reads.",
            "- FLOW-02 A reader reads.",
            "- FLOW-002 a reader reads.",
            "- FLOW-002 A reader reads",
            "  and writes a summary.",
        ):
            self.write("CLAUDE.md", ROOT_CONTEXT + CORE_FLOWS + line + "\n")
            self.assert_one_finding("CLAUDE.md:16: a core flow is one line")

    def test_requirement_with_the_prefix_of_a_core_flow_is_rejected(self) -> None:
        requirement = (
            "\n### FLOW-002 Example\nThe app shall store every summary.\nRationale: one.\n"
        )
        self.write("CLAUDE.md", ROOT_CONTEXT + requirement)
        self.write("server/tests/test_more.py", marked_test("FLOW-002"))
        findings = self.findings()
        self.assertEqual(len(findings), 2, findings)
        self.assertIn("CLAUDE.md:13: FLOW-002 names a core flow", findings[0])
        self.assertIn("test_more.py:4: FLOW-002 is not a line of the Core flows", findings[1])

    def test_core_flow_needs_exactly_one_test(self) -> None:
        self.write("CLAUDE.md", ROOT_CONTEXT + CORE_FLOWS)
        self.assert_one_finding("CLAUDE.md:15: no flow test carries FLOW-001")
        self.write("web/flows/read.spec.ts", FLOW_TEST)
        self.assertEqual(self.findings(), [])
        self.write("web/flows/again.spec.ts", 'test("FLOW-001 a reader reads again", () => {});\n')
        self.assert_one_finding("CLAUDE.md:15: FLOW-001 is carried by 2 tests")

    def test_two_tests_of_a_core_flow_in_one_file_are_rejected(self) -> None:
        self.write("CLAUDE.md", ROOT_CONTEXT + CORE_FLOWS)
        self.write("web/flows/read.spec.ts", FLOW_TEST + FLOW_TEST)
        findings = self.findings()
        self.assertEqual(len(findings), 2, findings)
        self.assertIn("CLAUDE.md:15: FLOW-001 is carried by 2 tests", findings[0])
        self.assertIn("web/flows/read.spec.ts:2: a flow test file holds one test", findings[1])

    def test_flow_test_file_holds_one_test(self) -> None:
        self.write("CLAUDE.md", ROOT_CONTEXT + CORE_FLOWS)
        for name, second in (
            ("a test without an ID", 'test("a reader reads again", () => {});\n'),
            ("a test of a requirement", 'test("SES-001 asks for a summary", () => {});\n'),
            ("a skipped test", 'test.skip("a reader reads again", () => {});\n'),
            ("the only test", 'test.only("a reader reads again", () => {});\n'),
            ("a test in a group", 'test.describe("more", () => {\n  test("again", run);\n});\n'),
            ("a title after a line break", 'test(\n  "a reader reads again",\n  run,\n);\n'),
        ):
            with self.subTest(name):
                self.write("web/flows/read.spec.ts", FLOW_TEST + second)
                findings = self.findings()
                self.assertEqual(len(findings), 1, findings)
                self.assertIn("web/flows/read.spec.ts:", findings[0])
                self.assertIn("a flow test file holds one test, and this is another", findings[0])

    def test_what_is_no_test_does_not_count_as_a_test_of_a_flow_test_file(self) -> None:
        self.write("CLAUDE.md", ROOT_CONTEXT + CORE_FLOWS)
        for name, other in (
            ("a hook", "test.beforeEach(async ({ page }) => {\n  await page.goto('/');\n});\n"),
            ("a setting", 'test.use({ locale: "nl" });\n'),
            ("a comment", '// test("a reader reads again", () => {});\n'),
            ("a template", 'const code = `\ntest("a reader reads again", () => {});\n`;\n'),
            ("a call of another name", 'contest("a reader reads again", () => {});\n'),
        ):
            with self.subTest(name):
                self.write("web/flows/read.spec.ts", other + FLOW_TEST)
                self.assertEqual(self.findings(), [])

    def test_tests_of_one_file_outside_the_flow_tests_are_not_counted(self) -> None:
        self.write(
            "web/src/session.test.ts",
            'test("SES-001 asks for a summary", () => {});\ntest("stores it", () => {});\n',
        )
        self.assertEqual(self.findings(), [])

    def test_core_flow_is_carried_by_a_flow_test_only(self) -> None:
        self.write("CLAUDE.md", ROOT_CONTEXT + CORE_FLOWS)
        self.write("web/flows/read.spec.ts", FLOW_TEST)
        self.write("web/src/read.test.ts", FLOW_TEST)
        self.assert_one_finding("web/src/read.test.ts:1: FLOW-001 is a core flow")
        (self.root / "web/flows/read.spec.ts").unlink()
        findings = self.findings()
        self.assertEqual(len(findings), 2, findings)
        self.assertIn("CLAUDE.md:15: no flow test carries FLOW-001", findings[0])

    def test_core_flow_is_carried_by_a_test_that_runs_only(self) -> None:
        self.write("CLAUDE.md", ROOT_CONTEXT + CORE_FLOWS)
        title = '"FLOW-001 a reader reads"'
        for name, source in (
            ("a line comment", f"// test({title}, () => {{}});\n"),
            ("a block comment", f"/*\ntest({title}, () => {{}});\n*/\n"),
            ("a documentation comment", f"/**\ntest({title}, () => {{}});\n */\n"),
            ("a skipped test", f"test.skip({title}, () => {{}});\n"),
            ("a test to repair", f"test.fixme({title}, () => {{}});\n"),
            ("a step", f'test("reads", async () => {{\n  await test.step({title}, step);\n}});\n'),
            ("an empty group", f"test.describe({title}, () => {{}});\n"),
            (
                "a test in a group",
                f'test.describe("reading", () => {{\n  test({title}, run);\n}});\n',
            ),
            ("a string", f"const title = {title};\n"),
            ("a string of code", f"const code = 'test({title}, () => {{}});';\n"),
            ("a template", f"const code = `\ntest({title}, () => {{}});\n`;\n"),
            ("a call of another name", f"contest({title}, () => {{}});\n"),
            ("a title after a line break", f"test(\n  {title},\n  run,\n);\n"),
        ):
            with self.subTest(name):
                self.write("web/flows/read.spec.ts", source)
                findings = self.findings()
                self.assertTrue(
                    any(
                        "CLAUDE.md:15: no flow test carries FLOW-001" in found for found in findings
                    ),
                    findings,
                )

    def test_test_after_a_comment_or_a_string_carries_its_core_flow(self) -> None:
        self.write("CLAUDE.md", ROOT_CONTEXT + CORE_FLOWS)
        self.write(
            "web/flows/read.spec.ts",
            '/* The first flow. */\n/** A reader. */\nconst api = "**/api/**"; // all of it\n'
            "const note = `it's\nlate`;\n" + FLOW_TEST,
        )
        self.assertEqual(self.findings(), [])

    def test_mention_that_is_no_running_test_is_reported_where_it_stands(self) -> None:
        self.write("CLAUDE.md", ROOT_CONTEXT + CORE_FLOWS)
        self.write("web/flows/read.spec.ts", FLOW_TEST)
        self.write("web/flows/skipped.spec.ts", FLOW_TEST.replace("test(", "test.skip("))
        self.assert_one_finding("web/flows/skipped.spec.ts:1: FLOW-001 is a core flow")

    def test_flow_test_lives_in_the_directory_that_playwright_runs(self) -> None:
        self.write("CLAUDE.md", ROOT_CONTEXT + CORE_FLOWS)
        for path in (
            "tools/flows/read.spec.ts",
            "flows/read.spec.ts",
            "web/flows/more/read.spec.ts",
        ):
            with self.subTest(path):
                self.write(path, FLOW_TEST)
                findings = self.findings()
                self.assertEqual(len(findings), 2, findings)
                self.assertIn("CLAUDE.md:15: no flow test carries FLOW-001", findings[0])
                self.assertIn(f"{path}:1: FLOW-001 is a core flow", findings[1])
                (self.root / path).unlink()

    def test_flow_test_carries_one_core_flow(self) -> None:
        second = "- FLOW-002 A reader answers a quiz.\n"
        self.write("CLAUDE.md", ROOT_CONTEXT + CORE_FLOWS + second)
        self.write(
            "web/flows/read.spec.ts", 'test("FLOW-001 FLOW-002 a reader reads", () => {});\n'
        )
        self.assert_one_finding(
            "web/flows/read.spec.ts:1: a flow test carries one core flow; this title names"
            " FLOW-001 and FLOW-002"
        )

    def test_flow_test_carries_a_core_flow_and_requirements(self) -> None:
        self.write("CLAUDE.md", ROOT_CONTEXT + CORE_FLOWS)
        self.write("web/flows/read.spec.ts", 'test("FLOW-001 SES-001 a reader reads", () => {});\n')
        self.assertEqual(self.findings(), [])

    def test_flow_identifier_in_a_flow_test_needs_a_line_in_the_section(self) -> None:
        self.write("CLAUDE.md", ROOT_CONTEXT + CORE_FLOWS)
        self.write("web/flows/read.spec.ts", FLOW_TEST)
        self.write("web/flows/quiz.spec.ts", FLOW_TEST.replace("FLOW-001", "FLOW-009"))
        self.assert_one_finding(
            "web/flows/quiz.spec.ts:1: FLOW-009 is not a line of the Core flows section"
        )

    # --- History wording -----------------------------------------------------

    def test_history_wording_is_rejected_in_context_files(self) -> None:
        self.write(
            "CLAUDE.md",
            ROOT_CONTEXT + "\n## Decisions\n\n- The app is no longer a web application only.\n",
        )
        self.assert_one_finding('CLAUDE.md:15: "no longer" describes history')

    def test_passive_used_to_is_not_history_wording(self) -> None:
        self.write(
            "CLAUDE.md",
            ROOT_CONTEXT + "\n## Decisions\n\n- A passage is used to produce an assessment.\n",
        )
        self.assertEqual(self.findings(), [])

    # --- Rules ---------------------------------------------------------------

    def test_rule_that_is_scoped_and_points_at_files_that_exist_has_no_findings(self) -> None:
        self.write(RULE_FILE, RULE)
        self.assertEqual(self.findings(), [])

    def test_rule_over_its_word_budget_is_rejected(self) -> None:
        self.write(RULE_FILE, padded(RULE, 400))
        self.assertEqual(self.findings(), [])
        self.write(RULE_FILE, padded(RULE, 401))
        self.assert_one_finding(f"{RULE_FILE}:")
        self.assertIn("the budget is 400", self.findings()[0])

    def test_history_wording_is_rejected_in_a_rule(self) -> None:
        self.write(RULE_FILE, RULE + "- A port was previously an abstract class.\n")
        self.assert_one_finding(f'{RULE_FILE}:11: "previously" describes history')

    def test_rule_without_frontmatter_is_rejected(self) -> None:
        self.write(RULE_FILE, RULE.split("---\n")[2])
        self.assert_one_finding(f"{RULE_FILE}:1: a rule starts with the paths it holds for")

    def test_frontmatter_that_is_never_closed_is_rejected(self) -> None:
        self.write(RULE_FILE, RULE.replace('"\n---\n', '"\n'))
        self.assert_one_finding(f"{RULE_FILE}:1: a rule starts with the paths it holds for")

    def test_frontmatter_without_a_glob_is_rejected(self) -> None:
        self.write(RULE_FILE, RULE.replace('  - "server/**/*.py"\n', ""))
        self.assert_one_finding(f"{RULE_FILE}:1: a rule starts with the paths it holds for")

    def test_frontmatter_field_other_than_paths_is_rejected(self) -> None:
        self.write(RULE_FILE, RULE.replace("paths:\n", "description: Python\npaths:\n"))
        self.assert_one_finding(f"{RULE_FILE}:2: a rule starts with the paths it holds for")

    def test_glob_that_is_not_a_quoted_list_item_is_rejected(self) -> None:
        self.write(RULE_FILE, RULE.replace('  - "server/**/*.py"', "  - server/**/*.py"))
        self.assert_one_finding(f"{RULE_FILE}:3: write each glob of paths as")

    def test_glob_that_matches_no_file_is_rejected(self) -> None:
        self.write(RULE_FILE, RULE.replace("server/**/*.py", "backend/**/*.py"))
        self.assert_one_finding(
            f'{RULE_FILE}:3: "backend/**/*.py" matches no file, so the rule never loads'
        )

    def test_globs_match_as_claude_code_matches_them(self) -> None:
        self.write("web/src/logic/books.ts", "export const books = 1;\n")
        self.write("web/src/components/Screen.tsx", "export const screen = 1;\n")
        matching = (
            "*.py",
            "/CLAUDE.md",
            "server/**",
            "server/**/*",
            "server/tests/*.py",
            "server/tests/test_?ession.py",
            "web/src/**/*.{ts,tsx}",
            "web/src/{logic,components}/*.ts*",
        )
        for glob in matching:
            with self.subTest(glob=glob):
                self.write(RULE_FILE, RULE.replace("server/**/*.py", glob))
                self.assertEqual(self.findings(), [])
        matching_nothing = (
            "/*.py",
            "server/*.py",
            "tests/*.py",
            "web/*.ts",
            "web/src/**/*.{js,jsx}",
        )
        for glob in matching_nothing:
            with self.subTest(glob=glob):
                self.write(RULE_FILE, RULE.replace("server/**/*.py", glob))
                self.assert_one_finding(f'{RULE_FILE}:3: "{glob}" matches no file')

    def test_glob_that_matches_every_file_is_rejected(self) -> None:
        for glob in ("**", "*", "**/*", "/**", "{**,server/**}"):
            with self.subTest(glob=glob):
                self.write(RULE_FILE, RULE.replace("server/**/*.py", glob))
                self.assert_one_finding(f'{RULE_FILE}:3: "{glob}" matches every file')

    def test_file_of_a_rules_directory_that_claude_code_does_not_load_is_rejected(self) -> None:
        for name in ("python.txt", "python.mdc", "python.md.bak", "python", "web/screens.yaml"):
            with self.subTest(name=name):
                path = f".claude/rules/{name}"
                self.write(path, RULE)
                self.assert_one_finding(f"{path}:1: Claude Code loads a rule from a file that ends")
                (self.root / path).unlink()

    def test_rule_in_a_directory_of_the_rules_directory_is_checked(self) -> None:
        path = ".claude/rules/server/python.md"
        self.write(path, RULE.replace("server/**/*.py", "backend/**/*.py"))
        self.assert_one_finding(f'{path}:3: "backend/**/*.py" matches no file')

    def test_rule_of_a_directory_holds_for_the_files_of_that_directory(self) -> None:
        path = "server/.claude/rules/python.md"
        self.write(path, RULE.replace("server/**/*.py", "tests/*.py"))
        self.assertEqual(self.findings(), [])
        self.write(path, RULE)
        self.assert_one_finding(f'{path}:3: "server/**/*.py" matches no file')

    def test_rule_of_a_directory_is_checked_as_the_rules_of_the_root(self) -> None:
        path = "server/.claude/rules/python.md"
        rule = RULE.replace("server/**/*.py", "tests/*.py")
        self.write(path, padded(rule + "- A port was previously an abstract class.\n", 401))
        self.write("server/.claude/rules/python.txt", rule)
        found = self.findings()
        self.assertEqual(len(found), 3, found)
        self.assertIn(f'{path}:11: "previously" describes history', found[0])
        self.assertIn(f"{path}:12: ", found[1])
        self.assertIn("the budget is 400", found[1])
        self.assertIn("server/.claude/rules/python.txt:1: Claude Code loads a rule", found[2])

    def test_rule_that_names_a_file_that_does_not_exist_is_rejected(self) -> None:
        self.write(RULE_FILE, RULE.replace("test_session.py", "test_reading.py"))
        self.assert_one_finding(
            f'{RULE_FILE}:10: "server/tests/test_reading.py" names no file of the working copy'
        )

    def test_rule_may_name_a_directory_a_file_at_the_root_and_a_glob(self) -> None:
        named = "- See `server/tests/`, `server/tests`, `LANGUAGE.md` and `server/*/test_*.py`.\n"
        self.write(RULE_FILE, RULE + named)
        self.assertEqual(self.findings(), [])

    def test_rule_that_names_a_glob_that_matches_no_file_is_rejected(self) -> None:
        self.write(RULE_FILE, RULE + "- See `server/*/contract/*.py`.\n")
        self.assert_one_finding(
            f'{RULE_FILE}:11: "server/*/contract/*.py" names no file of the working copy'
        )

    def test_code_that_is_not_a_path_of_the_working_copy_is_not_checked(self) -> None:
        code = "- Run `make check`. Use `@preact/signals`, `Rejected[Code]` and `async`/`await`.\n"
        self.write(RULE_FILE, RULE + code)
        self.assertEqual(self.findings(), [])

    def test_named_paths_are_checked_in_rules_and_skills_only(self) -> None:
        self.write("server/CLAUDE.md", "# Server\n\nSee `server/gone.py`.\n")
        self.assertEqual(self.findings(), [])

    # --- Skills --------------------------------------------------------------

    def test_skill_that_claude_code_reads_and_points_at_files_that_exist_has_no_findings(
        self,
    ) -> None:
        self.write(SKILL_FILE, SKILL)
        self.assertEqual(self.findings(), [])

    def test_skill_over_its_word_budget_is_rejected(self) -> None:
        self.write(SKILL_FILE, padded(SKILL, 650))
        self.assertEqual(self.findings(), [])
        self.write(SKILL_FILE, padded(SKILL, 651))
        self.assertIn("the budget is 650", self.findings()[0])

    def test_history_wording_is_rejected_in_a_skill(self) -> None:
        self.write(SKILL_FILE, SKILL + "2. The requirement was previously a comment.\n")
        self.assert_one_finding(f'{SKILL_FILE}:11: "previously" describes history')

    def test_skill_that_names_a_file_that_does_not_exist_is_rejected(self) -> None:
        self.write(SKILL_FILE, SKILL.replace("test_session.py", "test_reading.py"))
        self.assert_one_finding(
            f'{SKILL_FILE}:10: "server/tests/test_reading.py" names no file of the working copy'
        )

    def test_skill_without_frontmatter_is_rejected(self) -> None:
        self.write(SKILL_FILE, SKILL.split("---\n")[2])
        self.assert_one_finding(f"{SKILL_FILE}:1: a skill starts with its frontmatter")

    def test_frontmatter_of_a_skill_that_is_never_closed_is_rejected(self) -> None:
        self.write(SKILL_FILE, SKILL.replace("<idea>\n---\n", "<idea>\n"))
        self.assert_one_finding(f"{SKILL_FILE}:1: a skill starts with its frontmatter")

    def test_frontmatter_of_a_skill_without_a_field_is_rejected(self) -> None:
        self.write(SKILL_FILE, "---\n---\n" + SKILL.split("---\n")[2])
        self.assert_one_finding(f"{SKILL_FILE}:1: a skill starts with its frontmatter")

    def test_skill_without_a_description_is_rejected(self) -> None:
        self.write(SKILL_FILE, SKILL.replace(DESCRIPTION, ""))
        self.assert_one_finding(f"{SKILL_FILE}:1: the skill has no description")

    def test_field_that_claude_code_does_not_know_is_rejected(self) -> None:
        for field in ("desciption", "argument_hint", "title", "Description"):
            with self.subTest(field=field):
                self.write(SKILL_FILE, SKILL.replace("argument-hint", field))
                self.assert_one_finding(f'{SKILL_FILE}:3: "{field}" is no field of a skill')

    def test_every_field_that_takes_one_line_is_accepted(self) -> None:
        fields = (
            "name: feature\nwhen_to_use: The person has an idea.\narguments: idea\n"
            "disable-model-invocation: true\nuser-invocable: true\nallowed-tools: Read Grep\n"
            "disallowed-tools: WebFetch\nmodel: sonnet\neffort: low\ncontext: fork\n"
            "agent: general-purpose\nbackground: false\npaths: server/**/*.py, web/src/**\n"
            "shell: bash\nlicense: GPL-3.0-or-later\ncompatibility: Claude Code\n"
        )
        self.write(SKILL_FILE, SKILL.replace(DESCRIPTION, DESCRIPTION + fields))
        self.assertEqual(self.findings(), [])

    def test_frontmatter_line_that_is_no_field_with_a_value_is_rejected(self) -> None:
        for line in ("argument-hint:", "  - idea", "", "# The idea.", "argument-hint:<idea>"):
            with self.subTest(line=line):
                self.write(SKILL_FILE, SKILL.replace("argument-hint: <idea>", line))
                self.assert_one_finding(f'{SKILL_FILE}:3: write a field as "<field>: <value>"')

    def test_value_that_yaml_does_not_read_as_its_text_is_rejected(self) -> None:
        for value in (
            "Build a feature: from an idea to a change.",
            "Build a feature. # Use it for an idea.",
            '"Build a feature."',
            "'Build a feature.'",
            "[idea]",
            "{idea}",
            ">-",
            "|",
            "- an idea",
            "*idea",
            "&idea",
            "!idea",
            "%idea",
            "@idea",
            "`idea`",
            "The steps are these:",
        ):
            with self.subTest(value=value):
                self.write(SKILL_FILE, SKILL.replace("<idea>", value))
                self.assert_one_finding(f"{SKILL_FILE}:3: Claude Code reads the frontmatter as")

    def test_name_of_a_skill_is_the_name_of_its_directory(self) -> None:
        self.write(SKILL_FILE, SKILL.replace("argument-hint: <idea>", "name: feature"))
        self.assertEqual(self.findings(), [])
        self.write(SKILL_FILE, SKILL.replace("argument-hint: <idea>", "name: build"))
        self.assert_one_finding(f'{SKILL_FILE}:3: a person runs this skill as "/feature"')

    def test_file_that_claude_code_reads_as_no_skill_is_rejected(self) -> None:
        for path in (
            ".claude/skills/feature.md",
            ".claude/skills/SKILL.md",
            ".claude/skills/feature/skill.md",
            ".claude/skills/feature/README.md",
            ".claude/skills/web/feature/SKILL.md",
            "server/.claude/skills/feature.md",
        ):
            with self.subTest(path=path):
                self.write(path, SKILL)
                self.assert_one_finding(f"{path}:1: Claude Code reads a skill from")
                (self.root / path).unlink()

    def test_file_beside_a_skill_is_checked_as_a_context_file_only(self) -> None:
        self.write(SKILL_FILE, SKILL)
        self.write(".claude/skills/feature/examples.md", "# Examples\n\nSee `server/gone.py`.\n")
        self.write(".claude/skills/feature/scripts/next_id.py", "print(1)\n")
        self.assertEqual(self.findings(), [])
        self.write(".claude/skills/feature/examples.md", "The ID was previously a number.\n")
        self.assert_one_finding('.claude/skills/feature/examples.md:1: "previously" describes')

    def test_skill_of_a_directory_is_checked_as_the_skills_of_the_root(self) -> None:
        path = "server/.claude/skills/feature/SKILL.md"
        self.write(path, SKILL)
        self.assertEqual(self.findings(), [])
        self.write(path, SKILL.replace(DESCRIPTION, "").replace("test_session", "test_reading"))
        found = self.findings()
        self.assertEqual(len(found), 2, found)
        self.assertIn(f"{path}:1: the skill has no description", found[0])
        self.assertIn(f'{path}:9: "server/tests/test_reading.py" names no file', found[1])

    # --- Domain vocabulary ---------------------------------------------------

    def test_language_entry_that_does_not_parse_is_rejected(self) -> None:
        self.write("LANGUAGE.md", LANGUAGE + "\nStreak - days in a row.\n")
        self.assert_one_finding("LANGUAGE.md:9: not a term entry")

    def test_avoided_term_in_a_python_definition_is_rejected(self) -> None:
        self.write("server/src/people.py", "def load_students() -> None:\n    pass\n")
        self.assert_one_finding(
            'server/src/people.py:1: "student" is avoided; the term is "Reader"'
        )

    def test_avoided_term_of_two_words_is_found_in_a_typescript_definition(self) -> None:
        self.write("web/src/timer.ts", "export const readingBlockLength = 20;\n")
        self.assert_one_finding(
            'web/src/timer.ts:1: "reading block" is avoided; the term is "Reading session"'
        )

    def test_avoided_term_in_the_http_contract_is_rejected(self) -> None:
        self.write("api/openapi.yaml", "components:\n  schemas:\n    Pupil:\n      type: object\n")
        self.assert_one_finding('api/openapi.yaml:3: "pupil" is avoided; the term is "Reader"')

    def test_avoided_term_in_a_text_of_the_english_catalog_is_rejected(self) -> None:
        for name, entry in (
            ("a text", '  greeting: "Hello, student {name}!",\n'),
            ("a text on a line of its own", '  greeting:\n    "Hello, student {name}!",\n'),
            ("a plural", "  greeting: 'Hello, students!',\n"),
            ("a placeholder", '  greeting: "Hello, {student}!",\n'),
            ("a term of two words", '  greeting: "Start a reading block.",\n'),
            ("a template of several lines", "  greeting: `Hello,\n    student {name}!`,\n"),
            (
                "a template after a comment",
                "  /* A greeting. */\n  greeting: `Hello\n student!`,\n",
            ),
        ):
            with self.subTest(name):
                self.write("web/src/messages/en.ts", "export const en = {\n" + entry + "};\n")
                findings = self.findings()
                self.assertEqual(len(findings), 1, findings)
                self.assertIn("web/src/messages/en.ts:", findings[0])
                self.assertIn("is avoided; the term is", findings[0])

    def test_comment_in_the_english_catalog_is_no_text(self) -> None:
        for comment in ("  // Not for a student.\n", "  /*\n   * Not for a student.\n   */\n"):
            with self.subTest(comment=comment):
                entry = comment + '  greeting: "Hello!",\n'
                self.write("web/src/messages/en.ts", "export const en = {\n" + entry + "};\n")
                self.assertEqual(self.findings(), [])

    def test_texts_are_checked_in_the_english_catalog_only(self) -> None:
        entry = '  greeting: "Hallo, student {name}!",\n'
        self.write("web/src/messages/en.ts", 'export const en = {\n  greeting: "Hello!",\n};\n')
        self.write("web/src/messages/nl.ts", "export const nl = {\n" + entry + "};\n")
        self.write("web/src/logic/greeting.ts", 'export const name = "student";\n')
        self.assertEqual(self.findings(), [])

    def test_imported_name_is_not_a_definition(self) -> None:
        self.write(
            "web/src/view.tsx", 'import { Student } from "library";\nexport const view = Student;\n'
        )
        self.assertEqual(self.findings(), [])

    # --- Specification artifacts ---------------------------------------------

    def test_specification_directory_is_rejected(self) -> None:
        self.write("docs/design.md", "# Design\n")
        self.assert_one_finding("docs/design.md:1: specifications and plans are not committed")


if __name__ == "__main__":
    _ = unittest.main()
