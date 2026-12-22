# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests for what `make publish` does when the registry refuses a push.

The requirement markers are the ones that pytest reads, so this file needs
pytest.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

from tools.tests.test_repository_agreement import ROOT

# Stands in for docker: it records each call and refuses the first pushes.
DOCKER = """#!/bin/sh
echo "$*" >> calls
test "$1" = push || exit 0
test "$(grep -c '^push ' calls)" -gt "${REFUSED_PUSHES:-0}"
"""
NO_WAIT = "#!/bin/sh\nexit 0\n"
PUSHES = [
    f"push registry.example/dogear-{image}:abc"
    for image in ("core-server", "worker", "browser-app")
]


def publish(directory: Path, refused: int) -> tuple[subprocess.CompletedProcess[str], list[str]]:
    """Run `make publish` and return its result and the pushes it tried."""
    (directory / "bin").mkdir()
    for name, script in (("docker", DOCKER), ("sleep", NO_WAIT)):
        command = directory / "bin" / name
        _ = command.write_text(script, encoding="utf-8")
        command.chmod(0o755)
    result = subprocess.run(
        [
            "make",
            "--file",
            str(ROOT / "Makefile"),
            "publish",
            "REGISTRY=registry.example",
            "TAG=abc",
        ],
        cwd=directory,
        env={
            "PATH": f"{directory / 'bin'}{os.pathsep}{os.environ['PATH']}",
            "REFUSED_PUSHES": str(refused),
        },
        capture_output=True,
        encoding="utf-8",
        check=False,
    )
    calls = (directory / "calls").read_text(encoding="utf-8").splitlines()
    return result, [call for call in calls if call.startswith("push ")]


@pytest.mark.requirement("DEPLOY-006")
def test_a_refused_push_is_tried_again(tmp_path: Path) -> None:
    result, pushes = publish(tmp_path, refused=4)

    assert result.returncode == 0
    assert pushes == [PUSHES[0]] * 4 + PUSHES


@pytest.mark.requirement("DEPLOY-006")
def test_a_push_refused_five_times_fails_the_publication(tmp_path: Path) -> None:
    result, pushes = publish(tmp_path, refused=5)

    assert result.returncode != 0
    assert pushes == [PUSHES[0]] * 5
