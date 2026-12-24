"""A small invented story of four reading sessions with its cases, for the tests."""

import json
from pathlib import Path

SESSIONS = (
    "Tess kept the lantern of her brother. He had asked her to hide it from the miller.",
    "The miller limped since the flood. Tess thought that he hated her family.",
    "The miller had pulled her brother out of the water, and told nobody.",
    "Tess hung the lantern on the door of the mill. The miller wept and let her in.",
)
COMPLETE = "Tess gave the miller the lantern becos he saved her brother. He cried."
STOLEN = "Tess hung up the lantern that she had stolen. The miller cried."
STRANGER = "Tess hung up the lantern for the man who never helped them. He cried."
MISSING = "Tess hung a lantern on a door. A man cried and she went in."
OWN_VIEW = "Tess hung up the lantern for the man who saved her brother. I think he felt ashamed."
OWN_WORDS = "I think he felt ashamed"
TEXTS = (COMPLETE, STOLEN, STRANGER, MISSING, OWN_VIEW)


def summaries() -> list[dict[str, object]]:
    return [
        {"kind": "complete", "language": "en", "text": COMPLETE},
        {
            "kind": "mistake",
            "language": "en",
            "text": STOLEN,
            "fault": {
                "description": "Tess did not steal the lantern; her brother gave it to her.",
                "planted": "that she had stolen",
                "session": 1,
                "quote": "He had asked her to hide it",
            },
        },
        {
            "kind": "mistake",
            "language": "en",
            "text": STRANGER,
            "fault": {
                "description": "The miller did help: he saved the brother of Tess.",
                "planted": "the man who never helped them",
                "session": 3,
                "quote": "had pulled her brother out of the water",
            },
        },
        {
            "kind": "missing",
            "language": "en",
            "text": MISSING,
            "fault": {
                "description": "The summary leaves out that the miller saved her brother.",
                "session": 3,
                "quote": "had pulled her brother out of the water",
            },
        },
        {
            "kind": "interpretation",
            "language": "en",
            "text": OWN_VIEW,
            "interpretation": OWN_WORDS,
        },
    ]


def write_story(
    root: Path, name: str = "sample", held: list[dict[str, object]] | None = None
) -> Path:
    directory = root / name
    directory.mkdir(parents=True)
    for number, session in enumerate(SESSIONS, start=1):
        _ = (directory / f"session-{number}.txt").write_text(session, encoding="utf-8")
    content = {
        "language": "en",
        "level": "easy",
        "source": "written for this set",
        "summaries": summaries() if held is None else held,
    }
    _ = (directory / "cases.json").write_text(json.dumps(content), encoding="utf-8")
    return directory
