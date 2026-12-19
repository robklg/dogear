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


def working_copy() -> tuple[Path, list[str]]:
    """Return the root and every file that git tracks or would add."""
    root = Path(privacy_check.git("rev-parse", "--show-toplevel").strip())
    listed = privacy_check.git(
        "-C", str(root), "ls-files", "--cached", "--others", "--exclude-standard"
    )
    return root, [path for path in listed.splitlines() if (root / path).is_file()]
