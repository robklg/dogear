# SPDX-License-Identifier: GPL-3.0-or-later
"""The files of the working copy that the checks read."""

from __future__ import annotations

from pathlib import Path

from tools import privacy_check

# Written by a generator: `make generate` from api/openapi.yaml, and the mock API
# library for its service worker. The checks read the sources, not this output.
GENERATED = (
    "server/api/src/dogear_api/models.py",
    "server/api/src/dogear_api/server/",
    "web/src/api/generated/",
    "web/public/mockServiceWorker.js",
)


# What `git status --porcelain=v2 --branch` prints for a branch without a commit.
NO_COMMIT = "# branch.oid (initial)"


def has_commit(root: Path) -> bool:
    """Say whether the branch of the working copy has a commit."""
    status = privacy_check.git(
        "-C", str(root), "status", "--porcelain=v2", "--branch", "--untracked-files=no"
    )
    return NO_COMMIT not in status.splitlines()


def committed_text(root: Path, revision: str, path: str) -> str | None:
    """Return a file as a revision holds it, or None when the revision holds no such file.

    The tree of the revision says whether the file exists. A file that exists
    and cannot be read is a failure of git, which the caller reports: a
    damaged repository does not read as a missing file.
    """
    listed = privacy_check.git(
        "-C", str(root), "ls-tree", "--full-tree", "-z", "--name-only", revision, "--", path
    )
    if path not in listed.split("\0"):
        return None
    return privacy_check.git("-C", str(root), "show", f"{revision}:{path}")


def working_copy() -> tuple[Path, list[str]]:
    """Return the root and every file that git tracks or would add."""
    root = Path(privacy_check.git("rev-parse", "--show-toplevel").strip())
    listed = privacy_check.git(
        "-C", str(root), "ls-files", "--cached", "--others", "--exclude-standard"
    )
    return root, [path for path in listed.splitlines() if (root / path).is_file()]
