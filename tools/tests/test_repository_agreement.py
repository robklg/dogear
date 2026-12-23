# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests that files of the repository which state one thing twice agree.

Goal: a value that two tools need, and that no tool can read from one place,
is changed in every place or fails here.
"""

from __future__ import annotations

import re
import string
import unittest
from pathlib import Path

from dogear_domain.language import parse_language
from dogear_domain.rejection import Rejected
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


# The part of `make check` that no workflow runs. The git hooks run it before a
# push; a workflow runs after the push has published the commits.
CHECKED_BEFORE_A_PUSH = "privacy-check"


class ChecksOfCi(unittest.TestCase):
    def test_the_targets_of_a_run_line_are_read_up_to_its_options(self) -> None:
        workflow = (
            '        run: make check-fast REPORT="$RUNNER_TEMP/report"\n'
            "        run: make contract-diff migration-diff\n"
            '        run: make review-flags | tee -a "$GITHUB_STEP_SUMMARY"\n'
        )
        self.assertEqual(
            targets_run(workflow),
            {"check-fast", "contract-diff", "migration-diff", "review-flags"},
        )

    def test_the_prerequisites_of_a_target_end_at_its_description(self) -> None:
        makefile = "check: check-fast test-flows ## Run every check\n\ncheck-fast: lint\n"
        self.assertEqual(prerequisites(makefile, "check"), ["check-fast", "test-flows"])

    def test_a_workflow_runs_each_part_of_make_check_but_the_privacy_check(self) -> None:
        parts = prerequisites(read("Makefile"), "check")
        self.assertIn(CHECKED_BEFORE_A_PUSH, parts)
        parts.remove(CHECKED_BEFORE_A_PUSH)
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

    def test_the_mock_api_worker_file_is_written_by_the_pinned_msw(self) -> None:
        pinned = one(rf'"msw": "{VERSION}"', read("web/package.json"))
        written = one(
            rf"const PACKAGE_VERSION = '{VERSION}'", read("web/public/mockServiceWorker.js")
        )
        self.assertEqual(written, pinned)


class BoundsOfTheCoreServer(unittest.TestCase):
    """The stand-ins of the browser app refuse what the core server refuses."""

    def stand_in(self, name: str) -> int:
        return int(
            one(rf"export const {name} = ([\d_]+);", read("web/src/mock/core-server.ts")).replace(
                "_", ""
            )
        )

    def test_the_bounds_of_a_book_are_those_of_the_core_server(self) -> None:
        books = read("server/domain/src/dogear_domain/books.py")
        self.assertEqual(
            (self.stand_in("BOOK_TITLE_MAX_LENGTH"), self.stand_in("BOOK_PAGE_COUNT_MAX")),
            (
                int(one(r"TITLE_MAX_LENGTH = ([\d_]+)", books).replace("_", "")),
                int(one(r"PAGE_COUNT_MAX = ([\d_]+)", books).replace("_", "")),
            ),
        )

    def test_the_bounds_of_an_author_and_of_a_search_are_those_of_the_core_server(self) -> None:
        books = read("server/domain/src/dogear_domain/books.py")
        self.assertEqual(
            (self.stand_in("AUTHOR_MAX_LENGTH"), self.stand_in("SEARCH_MAX_LENGTH")),
            (
                int(one(r"AUTHOR_MAX_LENGTH = ([\d_]+)", books).replace("_", "")),
                int(one(r"SEARCH_MAX_LENGTH = ([\d_]+)", books).replace("_", "")),
            ),
        )

    def test_the_bound_of_a_summary_is_that_of_the_core_server(self) -> None:
        reading = read("server/domain/src/dogear_domain/reading.py")
        self.assertEqual(
            self.stand_in("SUMMARY_MAX_LENGTH"),
            int(one(r"SUMMARY_MAX_LENGTH = ([\d_]+)", reading).replace("_", "")),
        )

    def test_the_app_counts_a_summary_down_to_the_bound_of_the_core_server(self) -> None:
        reading = read("server/domain/src/dogear_domain/reading.py")
        room = read("web/src/logic/summary-room.ts")
        self.assertEqual(
            int(one(r"export const SUMMARY_MAX_LENGTH = ([\d_]+);", room).replace("_", "")),
            int(one(r"SUMMARY_MAX_LENGTH = ([\d_]+)", reading).replace("_", "")),
        )

    def test_the_bound_of_the_photos_of_a_session_is_that_of_the_core_server(self) -> None:
        reading = read("server/domain/src/dogear_domain/reading.py")
        self.assertEqual(
            self.stand_in("SCAN_LIMIT"),
            int(one(r"SCAN_LIMIT = ([\d_]+)", reading).replace("_", "")),
        )

    def test_the_core_server_and_the_stand_in_accept_the_same_languages(self) -> None:
        shipped = read("web/node_modules/iso-639-1/src/data.js")
        stand_in = set(re.findall(r"^  ([a-z]{2}): \{", shipped, re.MULTILINE))
        letters = string.ascii_lowercase
        server = {
            pair
            for pair in (first + second for first in letters for second in letters)
            if not isinstance(parse_language(pair), Rejected)
        }
        self.assertTrue(stand_in)
        self.assertEqual(sorted(stand_in - server), [])
        self.assertEqual(sorted(server - stand_in), [])


class GeneratedServer(unittest.TestCase):
    def test_the_generator_leaves_no_entry_point_that_nothing_imports(self) -> None:
        # The generator writes `main.py` and `README.md` for services of its own naming;
        # the composition root of `dogear_api` serves the app instead.
        package = ROOT / "server" / "api" / "src" / "dogear_api" / "server"
        found = [name for name in ("main.py", "README.md") if (package / name).exists()]
        self.assertEqual(found, [])

    def test_the_makefile_drops_them_where_it_generates_and_where_it_checks(self) -> None:
        self.assertEqual(read("Makefile").count("$(SERVER_UNUSED)"), 2)


if __name__ == "__main__":
    _ = unittest.main()
