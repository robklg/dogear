#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Report what a working copy lacks before work can start safely.

Goal: a person or an agent learns from one command whether the safeguards
are active, and how to repair each one that is not. The exit status is
non-zero when a check fails.
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Sequence

from tools import privacy_check
from tools.privacy_check import ConfigurationError

MINIMUM_PYTHON = (3, 9)
HOOKS_PATH = "tools/githooks"
HOOKS = ("pre-commit", "commit-msg")


@dataclass(frozen=True)
class Result:
    passed: bool
    detail: str


@dataclass(frozen=True)
class Check:
    name: str
    run: Callable[[], Result]


def check_python() -> Result:
    version = ".".join(str(part) for part in sys.version_info[:3])
    if sys.version_info[:2] >= MINIMUM_PYTHON:
        return Result(True, version)
    required = ".".join(str(part) for part in MINIMUM_PYTHON)
    return Result(False, f"{version} found; install Python {required} or later")


def check_git_hooks() -> Result:
    try:
        root = Path(privacy_check.git("rev-parse", "--show-toplevel").strip())
        configured = privacy_check.git("config", "--default", "", "--get", "core.hooksPath").strip()
    except ConfigurationError as error:
        return Result(False, str(error))
    if configured != HOOKS_PATH:
        return Result(False, "inactive; run: make setup")
    not_executable = [hook for hook in HOOKS if not os.access(root / HOOKS_PATH / hook, os.X_OK)]
    if not_executable:
        return Result(False, f"not executable: {', '.join(not_executable)}")
    return Result(True, "active")


def check_private_terms() -> Result:
    path = privacy_check.private_terms_path()
    try:
        terms = privacy_check.load_private_terms(path)
    except ConfigurationError as error:
        return Result(False, str(error))
    return Result(True, f"{len(terms)} terms")


CHECKS: tuple[Check, ...] = (
    Check("Python", check_python),
    Check("Git hooks", check_git_hooks),
    Check("Private terms file", check_private_terms),
)


def main(checks: Sequence[Check] = CHECKS) -> int:
    failed = 0
    for check in checks:
        result = check.run()
        failed += not result.passed
        status = "ok     " if result.passed else "MISSING"
        detail = result.detail.replace("\n", "\n" + " " * 10)
        print(f"{status}   {check.name}: {detail}")
    if failed:
        print(f"\n{failed} of {len(checks)} checks need attention.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
