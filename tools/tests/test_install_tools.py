# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests for the installer of pinned command-line tools."""

from __future__ import annotations

import hashlib
import unittest

from tools.install_tools import OASDIFF, ChecksumError, asset_for, verified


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
