# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests that files of the repository which state one thing twice agree.

Goal: a value that two tools need, and that no tool can read from one place,
is changed in every place or fails here.
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

from tools.doctor import MINIMUM_NODE

ROOT = Path(__file__).resolve().parent.parent.parent
# The targets that a `run:` line of a workflow gives to make, before its options.
MAKE_RUN = re.compile(r"\bmake((?: [a-z][a-z0-9-]*)+)")
PREREQUISITES = r"^{target}:(?P<names>[^#\n]*)"
VERSION = r"(\d+\.\d+\.\d+)"


def read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def prerequisites(makefile: str, target: str) -> list[str]:
    found = re.search(PREREQUISITES.format(target=re.escape(target)), makefile, re.MULTILINE)
    return found.group("names").split() if found else []


def targets_run(workflow: str) -> set[str]:
    targets: set[str] = set()
    for run in MAKE_RUN.finditer(workflow):
        targets.update(str(run.group(1)).split())
    return targets


def one(pattern: str, text: str) -> str:
    """Return what the one match of a pattern captured."""
    found = [str(match.group(1)) for match in re.finditer(pattern, text)]
    if len(found) != 1:
        message = f"{pattern} matches {len(found)} times"
        raise AssertionError(message)
    return found[0]


class ChecksOfCi(unittest.TestCase):
    def test_the_targets_of_a_run_line_are_read_up_to_its_options(self) -> None:
        workflow = (
            '        run: make check-fast REPORT="$RUNNER_TEMP/report"\n'
            "        run: make contract-diff migration-diff\n"
            '        run: make privacy-check | tee -a "$GITHUB_STEP_SUMMARY"\n'
        )
        self.assertEqual(
            targets_run(workflow),
            {"check-fast", "contract-diff", "migration-diff", "privacy-check"},
        )

    def test_the_prerequisites_of_a_target_end_at_its_description(self) -> None:
        makefile = "check: check-fast test-flows ## Run every check\n\ncheck-fast: lint\n"
        self.assertEqual(prerequisites(makefile, "check"), ["check-fast", "test-flows"])

    def test_a_workflow_runs_each_part_of_make_check(self) -> None:
        parts = prerequisites(read("Makefile"), "check")
        self.assertGreater(len(parts), 0)
        run: set[str] = set()
        for workflow in sorted((ROOT / ".github" / "workflows").glob("*.yml")):
            run |= targets_run(workflow.read_text(encoding="utf-8"))
        self.assertEqual([part for part in parts if part not in run], [])


class PinnedVersions(unittest.TestCase):
    def test_ci_installs_the_uv_of_the_image_build(self) -> None:
        image = one(rf"FROM ghcr\.io/astral-sh/uv:{VERSION}@", read("Dockerfile"))
        ci = one(rf'\n        version: "{VERSION}"', read(".github/actions/setup/action.yml"))
        self.assertEqual(ci, image)

    def test_each_package_is_built_by_the_uv_of_the_image_build(self) -> None:
        image = one(rf"FROM ghcr\.io/astral-sh/uv:{VERSION}@", read("Dockerfile"))
        packages = sorted((ROOT / "server").glob("*/pyproject.toml"))
        self.assertGreater(len(packages), 0)
        for package in packages:
            with self.subTest(package=package.parent.name):
                backend = one(rf'"uv_build>={VERSION},', package.read_text(encoding="utf-8"))
                self.assertEqual(backend, image)

    def test_ci_installs_the_node_of_the_image_build(self) -> None:
        image = one(rf"FROM node:{VERSION}-", read("Dockerfile"))
        ci = one(rf'node-version: "{VERSION}"', read(".github/actions/setup/action.yml"))
        self.assertEqual(ci, image)

    def test_the_oldest_node_is_the_same_wherever_it_is_named(self) -> None:
        oldest = ".".join(str(part) for part in MINIMUM_NODE)
        engines = one(r'"node": ">=(\d+\.\d+)\.\d+"', read("web/package.json"))
        readme = one(r"Node (\d+\.\d+) or later", read("README.md"))
        self.assertEqual((engines, readme), (oldest, oldest))


if __name__ == "__main__":
    _ = unittest.main()
