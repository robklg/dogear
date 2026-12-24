"""The stories and their cases, as `evals/stories/<name>/` holds them.

A case is one summary of the last reading session of a story. A mistake in it
shows only to who knows the earlier ones.
"""

from collections import Counter
from pathlib import Path
from typing import Literal, Self

from pydantic import Field, model_validator

from evals.cases import ROOT, Language, Record, occurs_once, read

STORIES = ROOT / "stories"
JUDGE_PAIRS = ROOT / "story-judge-pairs.json"
SESSIONS = 4

type StoryKind = Literal["complete", "mistake", "missing", "interpretation"]
KINDS: Counter[StoryKind] = Counter(
    {"complete": 1, "mistake": 2, "missing": 1, "interpretation": 1}
)


class StoryFault(Record):
    description: str
    # The reading session whose words hold the truth, or what is left out.
    session: int = Field(ge=1, le=SESSIONS)
    quote: str
    # The words of the summary that are wrong.
    planted: str | None = None


class StorySummary(Record):
    kind: StoryKind
    language: Language
    text: str
    fault: StoryFault | None = None
    # The words of the summary that hold the child's own view.
    interpretation: str | None = None

    @model_validator(mode="after")
    def check(self) -> Self:
        planted = self.fault.planted if self.fault else None
        parts = (self.fault is not None, planted is not None, self.interpretation is not None)
        needed = {
            "complete": (False, False, False),
            "mistake": (True, True, False),
            "missing": (True, False, False),
            "interpretation": (False, False, True),
        }[self.kind]
        if parts != needed:
            raise ValueError(f"the {self.kind} summary has the wrong parts")
        for words in (planted, self.interpretation):
            if words is not None:
                occurs_once(words, self.text)
        return self


class StoryFile(Record):
    language: Language
    level: str
    source: str
    summaries: tuple[StorySummary, ...]


class Story(StoryFile):
    name: str
    sessions: tuple[str, ...] = Field(min_length=SESSIONS, max_length=SESSIONS)

    @property
    def earlier(self) -> tuple[str, ...]:
        return self.sessions[:-1]

    @property
    def last(self) -> str:
        return self.sessions[-1]

    @model_validator(mode="after")
    def check(self) -> Self:
        if Counter(summary.kind for summary in self.summaries) != KINDS:
            raise ValueError("a story has two summaries with a mistake and one of each other kind")
        for summary in self.summaries:
            if summary.fault is None:
                continue
            if summary.kind == "mistake" and summary.fault.session == SESSIONS:
                raise ValueError("a mistake is about an earlier reading session")
            occurs_once(summary.fault.quote, self.sessions[summary.fault.session - 1])
        return self


def load_story(directory: Path) -> Story:
    held = StoryFile.model_validate_json(read(directory / "cases.json"))
    return Story(
        name=directory.name,
        language=held.language,
        level=held.level,
        source=held.source,
        summaries=held.summaries,
        sessions=tuple(
            read(directory / f"session-{number}.txt") for number in range(1, SESSIONS + 1)
        ),
    )


def load_stories(root: Path, names: tuple[str, ...] = ()) -> tuple[Story, ...]:
    """Load the named stories, or every story, in the order of their names."""
    found = sorted(path.name for path in root.iterdir() if path.is_dir())
    unknown = set(names) - set(found)
    if unknown:
        raise ValueError(f"no such story: {', '.join(sorted(unknown))}; there are: {found}")
    return tuple(load_story(root / name) for name in found if not names or name in names)
