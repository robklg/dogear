# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests for the installer of pinned command-line tools."""

from __future__ import annotations

import hashlib
import io
import os
import tarfile
import tempfile
import unittest
from pathlib import Path

from tools.install_tools import (
    OASDIFF,
    SQUAWK,
    TOOLS,
    Asset,
    ChecksumError,
    asset_for,
    installed_version,
    place,
    program_of,
    verified,
)

PLATFORMS = (("Darwin", "arm64"), ("Darwin", "x86_64"), ("Linux", "x86_64"), ("Linux", "aarch64"))


def archive_of(name: str, content: bytes) -> bytes:
    archive = io.BytesIO()
    with tarfile.open(fileobj=archive, mode="w:gz") as files:
        member = tarfile.TarInfo(name)
        member.size = len(content)
        files.addfile(member, io.BytesIO(content))
    return archive.getvalue()


class Installer(unittest.TestCase):
    def test_each_supported_platform_has_an_archive(self) -> None:
        self.assertEqual(
            asset_for(OASDIFF, "Darwin", "arm64").name, "oasdiff_1.46.0_darwin_all.tar.gz"
        )
        self.assertEqual(
            asset_for(OASDIFF, "Linux", "x86_64").name, "oasdiff_1.46.0_linux_amd64.tar.gz"
        )
        self.assertEqual(
            asset_for(OASDIFF, "Linux", "aarch64").name, "oasdiff_1.46.0_linux_arm64.tar.gz"
        )

    def test_every_tool_has_a_download_for_each_supported_platform(self) -> None:
        for tool in TOOLS:
            for system, machine in PLATFORMS:
                with self.subTest(tool=tool.name, system=system, machine=machine):
                    self.assertRegex(asset_for(tool, system, machine).sha256, "^[0-9a-f]{64}$")

    def test_a_download_names_the_version_of_its_tool(self) -> None:
        for tool in TOOLS:
            with self.subTest(tool=tool.name):
                self.assertIn(tool.version, tool.releases)

    def test_the_program_of_an_archive_is_the_file_with_the_name_of_the_tool(self) -> None:
        asset = Asset("oasdiff_1.46.0_linux_amd64.tar.gz", "")
        archive = archive_of("oasdiff", b"program")
        self.assertEqual(program_of(OASDIFF, asset, archive), b"program")

    def test_an_archive_without_the_program_is_reported(self) -> None:
        asset = Asset("oasdiff_1.46.0_linux_amd64.tar.gz", "")
        with self.assertRaises(LookupError):
            _ = program_of(OASDIFF, asset, archive_of("README.md", b"text"))

    def test_a_download_that_is_no_archive_is_the_program(self) -> None:
        asset = asset_for(SQUAWK, "Linux", "x86_64")
        self.assertEqual(asset.name, "squawk-linux-x64")
        self.assertEqual(program_of(SQUAWK, asset, b"program"), b"program")

    def test_a_placed_program_can_run_and_is_alone_in_its_directory(self) -> None:
        with tempfile.TemporaryDirectory() as name:
            directory = Path(name) / "bin"
            place(b"program", directory / "oasdiff")
            self.assertEqual((directory / "oasdiff").read_bytes(), b"program")
            self.assertTrue(os.access(directory / "oasdiff", os.X_OK))
            self.assertEqual([path.name for path in directory.iterdir()], ["oasdiff"])

    def test_an_update_replaces_a_program_and_never_rewrites_it(self) -> None:
        with tempfile.TemporaryDirectory() as name:
            target = Path(name) / "oasdiff"
            place(b"old", target)
            with target.open("rb") as running:
                place(b"new", target)
                self.assertEqual(running.read(), b"old")
            self.assertEqual(target.read_bytes(), b"new")

    def test_a_tool_is_installed_when_its_marker_and_its_program_are_there(self) -> None:
        with tempfile.TemporaryDirectory() as name:
            directory = Path(name)
            self.assertEqual(installed_version(OASDIFF, directory), "")
            _ = (directory / "oasdiff.version").write_text("1.46.0\n", encoding="utf-8")
            self.assertEqual(installed_version(OASDIFF, directory), "")
            place(b"program", directory / "oasdiff")
            self.assertEqual(installed_version(OASDIFF, directory), "1.46.0")

    def test_unsupported_platform_is_reported(self) -> None:
        with self.assertRaises(LookupError):
            _ = asset_for(OASDIFF, "Windows", "AMD64")

    def test_download_with_the_recorded_checksum_is_accepted(self) -> None:
        content = b"archive"
        self.assertEqual(verified(content, hashlib.sha256(content).hexdigest()), content)

    def test_download_with_another_checksum_is_rejected(self) -> None:
        with self.assertRaises(ChecksumError):
            _ = verified(b"tampered", hashlib.sha256(b"archive").hexdigest())


if __name__ == "__main__":
    _ = unittest.main()
