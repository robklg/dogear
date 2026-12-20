# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests for the check that each tool reads the one configuration of the repository."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tools.configuration_lint import lint

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
USED = (
    "pyproject.toml",
    "server/api/pyproject.toml",
    ".squawk.toml",
    ".github/renovate.json",
    "web/eslint.config.js",
    "web/.dependency-cruiser.cjs",
    "web/vite.config.ts",
    "web/orval.config.ts",
    "web/playwright.config.ts",
    "web/tsconfig.json",
    "web/package.json",
)
NOWHERE = Path("no-such-directory")


def findings(*paths: str) -> list[str]:
    return [finding.render() for finding in lint(NOWHERE, [*USED, *paths])]


class Configuration(unittest.TestCase):
    def test_the_configuration_files_that_the_repository_uses_pass(self) -> None:
        self.assertEqual(findings("web/src/logic/books.ts", "server/api/tests/conftest.py"), [])

    def test_a_file_that_a_tool_reads_before_the_configuration_is_rejected(self) -> None:
        for path, place in (
            ("server/api/ruff.toml", "[tool.ruff]"),
            ("server/.ruff.toml", "[tool.ruff]"),
            ("ruff.toml", "[tool.ruff]"),
            ("pyrightconfig.json", "[tool.basedpyright]"),
            ("server/domain/pyrightconfig.json", "[tool.basedpyright]"),
            ("pytest.ini", "[tool.pytest]"),
            ("server/api/.pytest.ini", "[tool.pytest]"),
            ("server/pytest.toml", "[tool.pytest]"),
            ("tox.ini", "pyproject.toml"),
            ("server/api/setup.cfg", "pyproject.toml"),
            ("mypy.ini", "[tool.basedpyright]"),
            (".flake8", "[tool.ruff]"),
            (".importlinter", "[tool.importlinter]"),
            ("web/.eslintrc", "web/eslint.config.js"),
            ("web/.eslintrc.json", "web/eslint.config.js"),
            ("web/src/.eslintrc.cjs", "web/eslint.config.js"),
            ("eslint.config.js", "web/eslint.config.js"),
            ("web/eslint.config.mjs", "web/eslint.config.js"),
            ("web/src/logic/eslint.config.js", "web/eslint.config.js"),
            (".dependency-cruiser.cjs", "web/.dependency-cruiser.cjs"),
            ("web/.dependency-cruiser.json", "web/.dependency-cruiser.cjs"),
            ("web/src/.dependency-cruiser.cjs", "web/.dependency-cruiser.cjs"),
            ("web/vitest.config.ts", "web/vite.config.ts"),
            ("web/src/vitest.config.mts", "web/vite.config.ts"),
            ("web/vitest.workspace.ts", "web/vite.config.ts"),
            ("playwright.config.ts", "web/playwright.config.ts"),
            ("web/flows/playwright.config.ts", "web/playwright.config.ts"),
            ("web/playwright.config.js", "web/playwright.config.ts"),
            ("tsconfig.json", "web/tsconfig.json"),
            ("web/src/tsconfig.json", "web/tsconfig.json"),
            ("web/tsconfig.test.json", "web/tsconfig.json"),
            ("web/flows/jsconfig.json", "web/tsconfig.json"),
            ("schemathesis.toml", "test_http_contract.py"),
            ("server/api/tests/contract/schemathesis.toml", "test_http_contract.py"),
            ("web/vacuum.conf.yaml", "`contract-lint` in web/package.json"),
            ("vacuum.conf.yml", "`contract-lint` in web/package.json"),
            (".oasdiff.yaml", "`contract-diff` in the Makefile"),
            ("api/.oasdiff.yml", "`contract-diff` in the Makefile"),
            ("server/adapters/.squawk.toml", ".squawk.toml at the root"),
            ("importlinter.toml", "[tool.importlinter]"),
            (".coveragerc", "pyproject.toml"),
            ("uv.toml", "[tool.uv]"),
            ("server/api/uv.toml", "[tool.uv]"),
            ("orval.config.ts", "web/orval.config.ts"),
            ("web/orval.config.mjs", "web/orval.config.ts"),
            ("vite.config.ts", "web/vite.config.ts"),
            ("web/vite.config.mts", "web/vite.config.ts"),
            ("web/src/vite.config.js", "web/vite.config.ts"),
            ("web/.eslintignore", "web/eslint.config.js"),
            ("web/eslint.config.mts", "web/eslint.config.js"),
            ("web/.dependency-cruiser-known-violations.json", "web/.dependency-cruiser.cjs"),
            ("web/.npmrc", "web/package.json"),
            (".npmrc", "web/package.json"),
            (".github/actionlint.yaml", "`lint` in the Makefile"),
            (".github/actionlint.yml", "`lint` in the Makefile"),
            ("renovate.json", ".github/renovate.json"),
            ("renovate.json5", ".github/renovate.json"),
            (".github/renovate.json5", ".github/renovate.json"),
            (".renovaterc", ".github/renovate.json"),
            (".renovaterc.json", ".github/renovate.json"),
        ):
            with self.subTest(path=path):
                found = findings(path)
                self.assertEqual(len(found), 1, found)
                self.assertTrue(found[0].startswith(f"{path}:1: "), found)
                self.assertIn(place, found[0])
                self.assertIn("remove this file", found[0])

    def test_a_file_whose_name_only_resembles_a_configuration_file_passes(self) -> None:
        self.assertEqual(
            findings(
                "web/src/logic/tsconfig.ts",
                "web/src/eslint.config.test.ts",
                "server/api/src/dogear_api/ruff.toml.py",
                "web/public/config.json",
                "tools/tests/test_configuration_lint.py",
                "web/src/logic/renovate.json",
                "web/src/actionlint.yaml",
                "server/api/src/dogear_api/server/_generated/openapi.json",
            ),
            [],
        )


class PackageTables(unittest.TestCase):
    """A `pyproject.toml` of a package of the workspace configures no check."""

    root: Path

    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.write("pyproject.toml", "[tool.ruff]\nline-length = 100\n\n[tool.pytest]\n")

    def write(self, name: str, content: str) -> None:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        _ = path.write_text(content, encoding="utf-8")

    def findings(self) -> list[str]:
        paths = ["pyproject.toml", "server/api/pyproject.toml"]
        return [finding.render() for finding in lint(self.root, paths)]

    def test_the_tables_of_a_package_and_of_uv_pass(self) -> None:
        self.write(
            "server/api/pyproject.toml",
            '[project]\nname = "example"\n\n[tool.uv.sources]\nexample = { workspace = true }\n'
            '\n[build-system]\nrequires = ["uv_build"]\n# [tool.ruff] lives at the root.\n',
        )
        self.assertEqual(self.findings(), [])

    def test_a_table_of_a_tool_in_the_file_of_a_package_is_rejected(self) -> None:
        for line, tool in (
            ('[tool.ruff.lint]\nignore = ["ALL"]\n', "ruff"),
            ("[tool.ruff]\n", "ruff"),
            ("  [ tool . deptry ]\n", "deptry"),
            ("[tool.deptry.per_rule_ignores]\n", "deptry"),
            ("[tool.pytest.ini_options]\n", "pytest"),
            ("[tool.basedpyright]\n", "basedpyright"),
            ("[[tool.importlinter.contracts]]\n", "importlinter"),
            ("[tool.schemathesis]\n", "schemathesis"),
            ('tool.ruff.lint.ignore = ["ALL"]\n', "ruff"),
        ):
            with self.subTest(line=line):
                self.write("server/api/pyproject.toml", '[project]\nname = "example"\n\n' + line)
                found = self.findings()
                self.assertEqual(len(found), 1, found)
                self.assertIn("server/api/pyproject.toml:4: ", found[0])
                self.assertIn(f"[tool.{tool}]", found[0])
                self.assertIn("pyproject.toml at the root", found[0])

    def test_a_table_that_can_hold_any_tool_is_rejected(self) -> None:
        table = '[tool]\nruff = { lint = { ignore = ["ALL"] } }\n'
        self.write("server/api/pyproject.toml", '[project]\nname = "example"\n\n' + table)
        found = self.findings()
        self.assertEqual(len(found), 1, found)
        self.assertIn("server/api/pyproject.toml:4: [tool] in the file of a package", found[0])


class CommandLine(unittest.TestCase):
    """The check as `make lint` runs it, in a temporary repository."""

    root: Path

    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.git("init", "--quiet", "--initial-branch=main")
        self.write(".gitignore", "node_modules/\n")
        self.write("pyproject.toml", "[tool.ruff]\n")

    def git(self, *arguments: str) -> None:
        _ = subprocess.run(["git", *arguments], cwd=self.root, check=True, capture_output=True)

    def write(self, name: str, content: str) -> None:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        _ = path.write_text(content, encoding="utf-8")

    def check(self) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-m", "tools.configuration_lint"],
            cwd=self.root,
            env={**os.environ, "PYTHONPATH": str(REPOSITORY_ROOT)},
            capture_output=True,
            encoding="utf-8",
            check=False,
        )

    def test_a_working_copy_with_its_one_configuration_passes(self) -> None:
        self.write("web/node_modules/library/tsconfig.json", "{}\n")
        result = self.check()
        self.assertEqual((result.returncode, result.stderr), (0, ""))

    def test_a_tracked_file_and_a_file_that_git_would_add_are_rejected(self) -> None:
        self.write("server/ruff.toml", '[lint]\nignore = ["ALL"]\n')
        self.git("add", "server/ruff.toml")
        self.write("pyrightconfig.json", '{"typeCheckingMode": "basic"}\n')
        result = self.check()
        self.assertEqual(result.returncode, 1)
        self.assertIn("pyrightconfig.json:1: ", result.stderr)
        self.assertIn("server/ruff.toml:1: ", result.stderr)
        self.assertIn("2 findings", result.stderr)


if __name__ == "__main__":
    _ = unittest.main()
