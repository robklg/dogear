# SPDX-License-Identifier: GPL-3.0-or-later
"""Write the commit of the working copy into a checkout of a deploy repository.

Goal: one commit of the deploy repository moves the manifests and the images
of the app together. The directory ``base`` of the deploy repository receives
the manifests of ``deploy/``, the image of each target of the Dockerfile with
the commit as its tag, and the commit in ``base/VERSION``. A commit that is
deployed already, or older than the deployed one, changes nothing
(DEPLOY-005), so two pushes in quick succession end on the newer one.

Usage: python -m tools.release <deploy directory> <registry> <target>...

The module uses the standard library only: it runs on the Python of a CI
runner.
"""

from __future__ import annotations

import enum
import shutil
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

MANIFESTS = "deploy"
BASE = "base"
VERSION = "VERSION"
KUSTOMIZATION = "kustomization.yaml"
# The deploy directory, the registry and one target or more.
ARGUMENTS = 3
USAGE = "usage: python -m tools.release <deploy directory> <registry> <target>..."


class Outcome(enum.Enum):
    RELEASED = "released"
    DEPLOYED_ALREADY = "deployed already"
    NEWER_DEPLOYED = "older than the deployed commit"
    NOT_COMMITTED = "not what deploy/ holds: commit its changes first"


def git(source: Path, *arguments: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(source), *arguments], capture_output=True, text=True, check=False
    )


def images(registry: str, targets: Sequence[str], commit: str) -> str:
    lines = ["images:"]
    for target in targets:
        lines += [
            f"  - name: dogear-{target}",
            f"    newName: {registry}/dogear-{target}",
            f"    newTag: {commit}",
        ]
    return "\n".join(lines) + "\n"


def release(source: Path, deploy: Path, registry: str, targets: Sequence[str]) -> Outcome:
    # base/VERSION names the commit, so the manifests are those of the commit.
    if git(source, "status", "--porcelain", "--", MANIFESTS).stdout.strip():
        return Outcome.NOT_COMMITTED
    commit = git(source, "rev-parse", "--verify", "HEAD").stdout.strip()
    base = deploy / BASE
    version = base / VERSION
    deployed = version.read_text(encoding="utf-8").strip() if version.is_file() else ""
    # A deployed commit that the history does not hold is no newer one.
    if deployed and git(source, "merge-base", "--is-ancestor", commit, deployed).returncode == 0:
        return Outcome.DEPLOYED_ALREADY if deployed == commit else Outcome.NEWER_DEPLOYED
    if base.exists():
        shutil.rmtree(base)
    base.mkdir(parents=True)
    for manifest in sorted((source / MANIFESTS).glob("*.yaml")):
        _ = shutil.copyfile(manifest, base / manifest.name)
    with (base / KUSTOMIZATION).open("a", encoding="utf-8") as kustomization:
        _ = kustomization.write(images(registry, targets, commit))
    _ = version.write_text(f"{commit}\n", encoding="utf-8")
    return Outcome.RELEASED


def main(arguments: Sequence[str]) -> int:
    if len(arguments) < ARGUMENTS or not all(arguments):
        print(USAGE, file=sys.stderr)
        return 2
    deploy, registry, *targets = arguments
    outcome = release(Path.cwd(), Path(deploy), registry, targets)
    print(f"the commit of this working copy is {outcome.value}")
    return 1 if outcome is Outcome.NOT_COMMITTED else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
