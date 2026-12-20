# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests for what the checks read of the working copy: the packages of the server."""

from __future__ import annotations

import re
import tempfile
import unittest
from pathlib import Path

from tools.files import hand_written_code, server_packages

REPOSITORY_ROOT = Path(__file__).resolve().parent.parent.parent
ROOT_PACKAGES = re.compile(r"^root_packages = \[(?P<names>[^\]]*)\]", re.MULTILINE)


class Packages(unittest.TestCase):
    root: Path

    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        for module in (
            "server/domain/src/dogear_domain/__init__.py",
            "server/domain/src/dogear_domain/books.py",
            "server/api/src/dogear_api/__init__.py",
            "server/api/src/dogear_api/models.py",
            "server/api/src/dogear_api/serve.py",
            "server/api/src/dogear_api/server/__init__.py",
            "server/api/src/dogear_api/services/__init__.py",
            "server/api/src/dogear_api/__pycache__/serve.pyc",
            "server/api/src/dogear_api/py.typed",
            "server/api/tests/test_serve.py",
        ):
            path = self.root / module
            path.parent.mkdir(parents=True, exist_ok=True)
            _ = path.write_text("", encoding="utf-8")

    def test_each_directory_with_modules_under_a_source_directory_is_a_package(self) -> None:
        self.assertEqual(server_packages(self.root), ["dogear_api", "dogear_domain"])

    def test_a_package_of_hand_written_code_is_named_whole(self) -> None:
        self.assertIn("dogear_domain", hand_written_code(self.root))

    def test_a_package_with_generated_code_is_named_by_its_other_modules(self) -> None:
        self.assertEqual(
            hand_written_code(self.root),
            ["dogear_api.serve", "dogear_api.services", "dogear_domain"],
        )


class Repository(unittest.TestCase):
    def test_the_import_contracts_cover_every_package_of_the_server(self) -> None:
        configuration = (REPOSITORY_ROOT / "pyproject.toml").read_text(encoding="utf-8")
        found = ROOT_PACKAGES.search(configuration)
        self.assertIsNotNone(found)
        names = re.findall(r'"([^"]+)"', found.group("names") if found else "")
        self.assertEqual(names, server_packages(REPOSITORY_ROOT))


if __name__ == "__main__":
    _ = unittest.main()
