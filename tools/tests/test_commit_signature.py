# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests for the model-neutral AI co-author trailer in commit messages."""

from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tools.commit_signature import NEUTRAL_TRAILER, neutral_signature

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
ADDRESS = "noreply" + "@" + "anthropic.com"


class NeutralSignature(unittest.TestCase):
    def test_model_name_is_removed_from_the_trailer(self) -> None:
        for trailer in (
            f"Co-Authored-By: Claude Fable 5.2 <{ADDRESS}>",
            f"Co-authored-by: Claude Opus 5.5 (1M context) <{ADDRESS}>",
            f"co-authored-by:   Claude Sonnet 5.5 <{ADDRESS}>  ",
        ):
            with self.subTest(trailer=trailer):
                message = f"feat: add timer\n\nReason.\n\n{trailer}\n"
                self.assertEqual(
                    neutral_signature(message), f"feat: add timer\n\nReason.\n\n{NEUTRAL_TRAILER}\n"
                )

    def test_neutral_trailer_is_left_unchanged(self) -> None:
        message = f"feat: add timer\n\n{NEUTRAL_TRAILER}\n"
        self.assertEqual(neutral_signature(message), message)

    def test_trailers_of_several_models_become_one_trailer(self) -> None:
        message = (
            "feat: add timer\n\n"
            f"Co-Authored-By: Claude Fable 5.2 <{ADDRESS}>\n"
            f"Co-Authored-By: Claude Haiku 5.5 <{ADDRESS}>\n"
        )
        self.assertEqual(neutral_signature(message), f"feat: add timer\n\n{NEUTRAL_TRAILER}\n")

    def test_other_co_authors_and_other_lines_are_left_unchanged(self) -> None:
        message = (
            "feat: support Claude Fable 5.2 as assessment model\n\n"
            "Co-authored-by: Zebedee Example <zebedee@example.com>\n"
            "Co-authored-by: Claudette Example <claudette@example.com>\n"
        )
        self.assertEqual(neutral_signature(message), message)

    def test_message_without_a_final_newline_keeps_its_ending(self) -> None:
        message = f"fix: timer\n\nCo-Authored-By: Claude Fable 5.2 <{ADDRESS}>"
        self.assertEqual(neutral_signature(message), f"fix: timer\n\n{NEUTRAL_TRAILER}")


class CommandLine(unittest.TestCase):
    def rewrite(self, content: str) -> str:
        with tempfile.TemporaryDirectory() as directory:
            message = Path(directory) / "COMMIT_EDITMSG"
            _ = message.write_text(content, encoding="utf-8")
            _ = subprocess.run(
                [sys.executable, "-m", "tools.commit_signature", str(message)],
                cwd=REPOSITORY_ROOT,
                check=True,
            )
            return message.read_text(encoding="utf-8")

    def test_message_file_is_rewritten_in_place(self) -> None:
        content = f"feat: add timer\n\nCo-Authored-By: Claude Fable 5.2 <{ADDRESS}>\n"
        self.assertEqual(self.rewrite(content), f"feat: add timer\n\n{NEUTRAL_TRAILER}\n")

    def test_message_file_without_a_signature_is_left_unchanged(self) -> None:
        content = "feat: add timer\n\n# a comment line from git\n"
        self.assertEqual(self.rewrite(content), content)


if __name__ == "__main__":
    _ = unittest.main()
