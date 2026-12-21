# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests for the report on what a working copy lacks."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from tools.doctor import HOOKS, missing_browsers

DRY_RUN = """Chrome Headless Shell 161.0.8219.4 (playwright chromium-headless-shell v1260)
  Install location:    {shell}
  Download url:        https://cdn.example/chrome-headless-shell.zip

FFmpeg (playwright ffmpeg v1013)
  Install location:    {ffmpeg}
  Download url:        https://cdn.example/ffmpeg.zip
  Download fallback 1: https://cdn.example/fallback/ffmpeg.zip
"""


class Hooks(unittest.TestCase):
    def test_every_hook_of_the_repository_is_checked_and_executable(self) -> None:
        directory = Path(__file__).resolve().parents[1] / "githooks"
        self.assertEqual(sorted(HOOKS), sorted(path.name for path in directory.iterdir()))
        self.assertIn("pre-push", HOOKS)


class Browsers(unittest.TestCase):
    """Each test reads what a dry run of the installation of Playwright prints."""

    root: Path

    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def dry_run(self) -> str:
        return DRY_RUN.format(
            shell=self.root / "chromium_headless_shell-1260", ffmpeg=self.root / "ffmpeg-1013"
        )

    def install(self, name: str) -> None:
        directory = self.root / name
        directory.mkdir()
        _ = (directory / "INSTALLATION_COMPLETE").write_text("", encoding="utf-8")

    def test_installed_browser_is_not_missing(self) -> None:
        self.install("chromium_headless_shell-1260")
        self.install("ffmpeg-1013")
        self.assertEqual(missing_browsers(self.dry_run()), [])

    def test_browser_without_its_directory_is_missing(self) -> None:
        self.install("ffmpeg-1013")
        self.assertEqual(
            missing_browsers(self.dry_run()),
            ["Chrome Headless Shell 161.0.8219.4"],
        )

    def test_browser_whose_download_was_interrupted_is_missing(self) -> None:
        self.install("ffmpeg-1013")
        (self.root / "chromium_headless_shell-1260").mkdir()
        self.assertEqual(
            missing_browsers(self.dry_run()),
            ["Chrome Headless Shell 161.0.8219.4"],
        )

    def test_dry_run_that_names_no_browser_is_reported(self) -> None:
        self.assertEqual(missing_browsers("npm error Missing script"), ["Chromium"])


if __name__ == "__main__":
    _ = unittest.main()
