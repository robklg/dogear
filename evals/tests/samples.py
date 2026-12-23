"""A small invented text with its cases, for the tests."""

import json
from pathlib import Path

SESSION_1 = "Noor found a brass key under the stairs. The key was cold. She hid it in a sock."
SESSION_2 = (
    "A crow tapped on the window at night. Noor opened it and the crow dropped a map. "
    "In the morning the dog had chewed the corner of the map. "
    "Noor walked to the old mill with the map in her coat."
)
COMPLETE = "A crow came at nigt and droped a map. The dog chewd a corner and Noor went to the mill."
MISSING = "A crow came at night and dropped a map. Noor went to the old mill."
MISTAKE = "A cat came at night and dropped a map. The dog chewed it and Noor went to the mill."
INVENTED = "A crow brought a map, the dog chewed it and at the mill a man gave her a lamp."


def essential_points() -> list[dict[str, str]]:
    return [
        {"statement": "A crow brings a map.", "quote": "the crow dropped a map"},
        {"statement": "The dog chews the map.", "quote": "the dog had chewed the corner"},
    ]


def summaries() -> list[dict[str, object]]:
    return [
        {"kind": "complete", "language": "en", "text": COMPLETE},
        {
            "kind": "missing",
            "language": "en",
            "text": MISSING,
            "fault": {
                "description": "The summary leaves out that the dog chewed the map.",
                "quote": "the dog had chewed the corner of the map",
            },
        },
        {
            "kind": "mistake",
            "language": "nl",
            "text": MISTAKE,
            "fault": {
                "description": "The summary says that a cat came; it was a crow.",
                "planted": "A cat came at night",
                "quote": "A crow tapped on the window",
            },
        },
        {
            "kind": "invented",
            "language": "en",
            "text": INVENTED,
            "fault": {
                "description": "No man gives Noor a lamp in the story.",
                "planted": "a man gave her a lamp",
            },
        },
    ]


def cases() -> dict[str, object]:
    return {
        "language": "en",
        "level": "easy",
        "source": "written for this set",
        "essential_points": essential_points(),
        "summaries": summaries(),
    }


def write_text(root: Path, name: str = "sample", content: dict[str, object] | None = None) -> Path:
    directory = root / name
    directory.mkdir(parents=True)
    _ = (directory / "session-1.txt").write_text(SESSION_1, encoding="utf-8")
    _ = (directory / "session-2.txt").write_text(SESSION_2, encoding="utf-8")
    _ = (directory / "cases.json").write_text(json.dumps(content or cases()), encoding="utf-8")
    return directory
