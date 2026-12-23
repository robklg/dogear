"""The texts and their cases, as `evals/texts/<name>/` holds them.

A case is one summary of the second session of a text. Its fault is what a
check has to find, so each quote of it occurs exactly once.
"""

from pathlib import Path
from typing import ClassVar, Literal, Self

from pydantic import BaseModel, ConfigDict, TypeAdapter, model_validator

ROOT = Path(__file__).parent
TEXTS = ROOT / "texts"
JUDGE_PAIRS = ROOT / "judge-pairs.json"

type Language = Literal["nl", "en", "fr"]
type Kind = Literal["complete", "missing", "mistake", "invented"]
KINDS: tuple[Kind, ...] = ("complete", "missing", "mistake", "invented")


class Record(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", frozen=True)


class EssentialPoint(Record):
    statement: str
    quote: str


class Fault(Record):
    description: str
    # The words of the summary that are wrong.
    planted: str | None = None
    # The words of the second session that hold what is left out or contradicted.
    quote: str | None = None


class Summary(Record):
    kind: Kind
    language: Language
    text: str
    fault: Fault | None = None


def occurs_once(quote: str, text: str) -> None:
    if text.count(quote) != 1:
        raise ValueError(f"the quote occurs {text.count(quote)} times, not once: {quote!r}")


class Text(Record):
    name: str
    language: Language
    level: str
    source: str
    session_1: str
    session_2: str
    essential_points: tuple[EssentialPoint, ...]
    summaries: tuple[Summary, ...]

    @model_validator(mode="after")
    def check(self) -> Self:
        if sorted(summary.kind for summary in self.summaries) != sorted(KINDS):
            raise ValueError(f"a text has one summary of each kind: {', '.join(KINDS)}")
        for point in self.essential_points:
            occurs_once(point.quote, self.session_2)
        for summary in self.summaries:
            self._check_fault(summary)
        return self

    def _check_fault(self, summary: Summary) -> None:
        fault = summary.fault
        planted = fault.planted if fault else None
        quote = fault.quote if fault else None
        needed = {
            "complete": (False, False),
            "missing": (False, True),
            "mistake": (True, True),
            "invented": (True, False),
        }[summary.kind]
        if (planted is not None, quote is not None) != needed:
            raise ValueError(f"the fault of the {summary.kind} summary has the wrong parts")
        if planted is not None:
            occurs_once(planted, summary.text)
        if quote is not None:
            occurs_once(quote, self.session_2)


class JudgePair(Record):
    a: str
    b: str
    same: bool


class CasesFile(Record):
    language: Language
    level: str
    source: str
    essential_points: tuple[EssentialPoint, ...]
    summaries: tuple[Summary, ...]


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8").strip()


def load_text(directory: Path) -> Text:
    held = CasesFile.model_validate_json(read(directory / "cases.json"))
    return Text(
        name=directory.name,
        language=held.language,
        level=held.level,
        source=held.source,
        session_1=read(directory / "session-1.txt"),
        session_2=read(directory / "session-2.txt"),
        essential_points=held.essential_points,
        summaries=held.summaries,
    )


def load_texts(root: Path, names: tuple[str, ...] = ()) -> tuple[Text, ...]:
    """Load the named texts, or every text, in the order of their names."""
    found = sorted(path.name for path in root.iterdir() if path.is_dir())
    unknown = set(names) - set(found)
    if unknown:
        raise ValueError(f"no such text: {', '.join(sorted(unknown))}; there are: {found}")
    return tuple(load_text(root / name) for name in found if not names or name in names)


def load_judge_pairs(path: Path = JUDGE_PAIRS) -> tuple[JudgePair, ...]:
    return TypeAdapter(tuple[JudgePair, ...]).validate_json(read(path))
