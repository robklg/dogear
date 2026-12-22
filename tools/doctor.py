# SPDX-License-Identifier: GPL-3.0-or-later
"""Report what a working copy lacks before work can start safely.

Goal: a person or an agent learns from one command whether the safeguards
are active, and how to repair each one that is not. The exit status is
non-zero when a check fails.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from tools import install_tools, privacy_check
from tools.privacy_check import ConfigurationError

MINIMUM_PYTHON = (3, 9)
MINIMUM_NODE = (22, 19)
HOOKS_PATH = "tools/githooks"
HOOKS = ("pre-commit", "pre-merge-commit", "commit-msg", "pre-push")
# The npm script with which `make setup` installs the browser of the flow
# tests. A dry run lists each download and the directory it is installed in.
BROWSER_DRY_RUN = (
    "npm",
    "--prefix",
    "web",
    "--silent",
    "run",
    "install-browser",
    "--",
    "--dry-run",
)
BROWSER_NAME = re.compile(r"^(\S.*?) \(playwright ")
# Playwright writes this file in the directory of a download as its last step.
INSTALLATION_MARKER = "INSTALLATION_COMPLETE"
INSTALL_LOCATION = re.compile(r"^\s+Install location:\s+(.+)$")


@dataclass(frozen=True)
class Result:
    passed: bool
    detail: str


@dataclass(frozen=True)
class Check:
    name: str
    run: Callable[[], Result]
    # A check that is not required is reported and does not fail the run.
    required: bool = True


def output_of(*command: str) -> str | None:
    """Return what a command prints, or None when it cannot run or fails."""
    try:
        completed = subprocess.run(
            command,
            check=False,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=20,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return completed.stdout.strip() if completed.returncode == 0 else None


def check_python() -> Result:
    version = ".".join(str(part) for part in sys.version_info[:3])
    if sys.version_info[:2] >= MINIMUM_PYTHON:
        return Result(passed=True, detail=version)
    required = ".".join(str(part) for part in MINIMUM_PYTHON)
    return Result(passed=False, detail=f"{version} found; install Python {required} or later")


def check_git_hooks() -> Result:
    try:
        root = Path(privacy_check.git("rev-parse", "--show-toplevel").strip())
        configured = privacy_check.git("config", "--default", "", "--get", "core.hooksPath").strip()
    except ConfigurationError as error:
        return Result(passed=False, detail=str(error))
    if configured != HOOKS_PATH:
        return Result(passed=False, detail="inactive; run: make setup")
    not_executable = [hook for hook in HOOKS if not os.access(root / HOOKS_PATH / hook, os.X_OK)]
    if not_executable:
        return Result(passed=False, detail=f"not executable: {', '.join(not_executable)}")
    return Result(passed=True, detail="active")


def check_private_terms() -> Result:
    path = privacy_check.private_terms_path()
    try:
        terms = privacy_check.load_private_terms(path)
    except ConfigurationError as error:
        return Result(passed=False, detail=str(error))
    return Result(passed=True, detail=f"{len(terms)} terms")


def check_uv() -> Result:
    version = output_of("uv", "--version")
    if version is None:
        return Result(passed=False, detail="not found; install it with: brew bundle")
    return Result(passed=True, detail=version)


def check_node() -> Result:
    version = output_of("node", "--version")
    npm = output_of("npm", "--version")
    if version is None or npm is None:
        detail = "node or npm cannot start; install Node with: brew bundle\n"
        return Result(
            passed=False, detail=detail + "and check that no older Node comes first on PATH"
        )
    found = tuple(int(part) for part in version.lstrip("v").split(".")[:2])
    if found < MINIMUM_NODE:
        required = ".".join(str(part) for part in MINIMUM_NODE)
        return Result(passed=False, detail=f"{version} found; install Node {required} or later")
    return Result(passed=True, detail=f"{version}, npm {npm}")


def check_dependencies() -> Result:
    missing = [name for name in (".venv", "web/node_modules") if not Path(name).is_dir()]
    if missing:
        return Result(passed=False, detail=f"{' and '.join(missing)} missing; run: make setup")
    return Result(passed=True, detail="installed")


def check_pinned_tools() -> Result:
    outdated = [
        f"{tool.name} {tool.version}"
        for tool in install_tools.TOOLS
        if install_tools.installed_version(tool, install_tools.DIRECTORY) != tool.version
    ]
    if outdated:
        return Result(passed=False, detail=f"{', '.join(outdated)} missing; run: make setup")
    return Result(passed=True, detail="installed")


def missing_browsers(dry_run: str) -> list[str]:
    """Return the downloads that a dry run of the installation lists and the device lacks."""
    missing: list[str] = []
    name = ""
    listed = 0
    for line in dry_run.splitlines():
        heading = BROWSER_NAME.match(line)
        location = INSTALL_LOCATION.match(line)
        if heading is not None:
            name = heading.group(1)
        elif location is not None:
            listed += 1
            if not (Path(location.group(1)) / INSTALLATION_MARKER).is_file():
                missing.append(name)
    return missing if listed else ["Chromium"]


def check_flow_browser() -> Result:
    missing = missing_browsers(output_of(*BROWSER_DRY_RUN) or "")
    if missing:
        return Result(passed=False, detail=f"{', '.join(missing)} missing; run: make setup")
    return Result(passed=True, detail="installed")


def check_container_runtime() -> Result:
    version = output_of("docker", "info", "--format", "{{.ServerVersion}}")
    if version is None:
        detail = "not running; `make run` and `make check` need it for PostgreSQL"
        return Result(passed=False, detail=detail)
    return Result(passed=True, detail=f"version {version}")


CHECKS: tuple[Check, ...] = (
    Check("Python", check_python),
    Check("Git hooks", check_git_hooks),
    Check("Private terms file", check_private_terms),
    Check("uv", check_uv),
    Check("Node", check_node),
    Check("Dependencies", check_dependencies),
    Check("Pinned tools", check_pinned_tools),
    Check("Browser of the flow tests", check_flow_browser),
    Check("Container runtime", check_container_runtime, required=False),
)


def main(checks: Sequence[Check] = CHECKS) -> int:
    failed = 0
    for check in checks:
        result = check.run()
        failed += check.required and not result.passed
        status = "ok     " if result.passed else "MISSING" if check.required else "note   "
        detail = result.detail.replace("\n", "\n" + " " * 10)
        print(f"{status}   {check.name}: {detail}")
    if failed:
        print(f"\n{failed} of {len(checks)} checks need attention.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
