# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests for the lint of context files, requirements and domain vocabulary."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from tools.context_lint import lint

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

# The marker is assembled at run time, so that the lint does not read these
# examples as tests of this repository.
MARK = "requirement"

CARRYING_TEST = f"""import pytest


@pytest.mark.{MARK}("SES-001")
def test_summary_is_requested() -> None:
    pass
"""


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

    # --- Sections and size ---------------------------------------------------

    def test_heading_outside_the_allowed_sections_is_rejected(self) -> None:
        self.write("CLAUDE.md", ROOT_CONTEXT + "\n## Status\n\nHalf done.\n")
        self.assert_one_finding('CLAUDE.md:13: section "Status" is not allowed')

    def test_root_only_section_is_rejected_in_a_nested_file(self) -> None:
        self.write("server/CLAUDE.md", "# Server\n\nServes.\n\n## Working rules\n\n- Rule.\n")
        self.assert_one_finding('server/CLAUDE.md:5: section "Working rules" is not allowed')

    def test_file_over_its_size_budget_is_rejected(self) -> None:
        self.write("server/CLAUDE.md", "# Server\n\n" + "A line.\n" * 60)
        self.assert_one_finding("server/CLAUDE.md:61: 62 lines; the budget is 60")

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
        tests = "".join(f'# {MARK}("SES-{number:03}")\n' for number in range(2, 6))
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
        self.write("server/tests/test_other.py", f'# {MARK}("SES-009")\n')
        self.assert_one_finding("server/tests/test_other.py:1: SES-009 is not defined in any")

    def test_identifier_in_a_typescript_test_title_carries_the_requirement(self) -> None:
        (self.root / "server/tests/test_session.py").unlink()
        self.write("web/src/session.test.ts", 'test("SES-001 asks for a summary", () => {});\n')
        self.assertEqual(self.findings(), [])

    def test_identifier_in_other_text_of_a_test_is_not_a_binding(self) -> None:
        self.write("server/tests/test_text.py", 'MESSAGE = "fix: timer\\n\\nRefs: SES-009"\n')
        self.assertEqual(self.findings(), [])

    def test_core_flow_needs_exactly_one_test(self) -> None:
        self.write("CLAUDE.md", ROOT_CONTEXT + "\n## Core flows\n\n- FLOW-001 A reader reads.\n")
        self.assert_one_finding("CLAUDE.md:15: no test carries FLOW-001")
        self.write("flows/read.spec.ts", 'test("FLOW-001 a reader reads", () => {});\n')
        self.assertEqual(self.findings(), [])
        self.write("flows/again.spec.ts", 'test("FLOW-001 a reader reads again", () => {});\n')
        self.assert_one_finding("CLAUDE.md:15: FLOW-001 is carried by 2 tests")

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
