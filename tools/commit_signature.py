#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Make the AI co-author trailer of a commit message model-neutral.

Goal: the commit history names the AI co-author in one fixed form. The
model that happened to be in use is not part of the history.

The ``commit-msg`` git hook runs this on the message file before git stores
the message. The module uses the standard library only and runs on
Python 3.9.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Sequence

NEUTRAL_TRAILER = "Co-Authored-By: Claude <noreply@anthropic.com>"

# A co-author trailer for Claude, with any model name after "Claude".
CLAUDE_TRAILER = re.compile(
    r"^co-authored-by:\s*Claude\b[^<]*<noreply@anthropic\.com>\s*$", re.IGNORECASE
)


def neutral_signature(message: str) -> str:
    """Return the message with every Claude trailer replaced by one neutral trailer."""
    lines = message.splitlines(keepends=True)
    result: list[str] = []
    seen = False
    for line in lines:
        if CLAUDE_TRAILER.match(line.rstrip("\r\n")) is None:
            result.append(line)
        elif not seen:
            ending = line[len(line.rstrip("\r\n")) :]
            result.append(NEUTRAL_TRAILER + ending)
            seen = True
    if result and lines and not lines[-1].endswith(("\n", "\r")):
        result[-1] = result[-1].rstrip("\r\n")
    return "".join(result)


def main(argv: Sequence[str] | None = None) -> int:
    arguments = sys.argv[1:] if argv is None else list(argv)
    if len(arguments) != 1:
        print("usage: commit_signature <commit message file>", file=sys.stderr)
        return 2
    path = Path(arguments[0])
    message = path.read_text(encoding="utf-8", errors="surrogateescape")
    rewritten = neutral_signature(message)
    if rewritten != message:
        path.write_text(rewritten, encoding="utf-8", errors="surrogateescape")
    return 0


if __name__ == "__main__":
    sys.exit(main())
