"""The evaluation of retellings: its cases, its requests and a run.

The judge is checked first. Then come the notes, the retellings and the
judgements, so that a run that stops at its bound compares equals.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Literal

from dogear_derived.tiers import ages_of as ages_of_tier
from dogear_domain.accounts import Tier
from dogear_domain.reading import Words, quote_start, quoted_words
from dogear_worker import story_note_instructions as note_settings
from dogear_worker.ports import BrokenOutput, NotesWritten, Told
from dogear_worker.retelling import checked as checked_retelling
from dogear_worker.retelling_instructions import DEFAULT_MODEL, EFFORT, MAX_TOKENS, Answer
from dogear_worker.rubrics import ages_of
from dogear_worker.story_notes import checked as checked_notes
from dogear_worker.story_notes import tagged
from dogear_worker_contract.story_notes import StoryNotes
from evals.basic_questions import TextKind, load_passages
from evals.cases import ROOT, Language, Record, read
from evals.models import Request
from evals.retelling_decision import (
    WHOLE_SET,
    Choice,
    Part,
    RetellingStanding,
    choice,
    decides,
    failed_parts,
)
from evals.retelling_instructions import Judged, judged_content, judging
from evals.retelling_variants import (
    NOTES_OF,
    VARIANTS,
    WORDINGS,
    Variant,
    Wording,
    judged_notes,
    notes_instructions,
    notes_material,
    retelling_asked,
)
from evals.session import NO_ANSWER, Row, Session, together

RETELLING_PASSAGES = ROOT / "retelling-passages"
PAIRS_FILE = ROOT / "retelling-judge-pairs.json"
REPETITIONS = 2
# The share of the pairs on which the judge has to be right, for each answer.
LEAST_RIGHT = (9, 10)
ANSWERS = ("main", "connected", "suits", "adds")
# The labels of the requests in the journal, followed by the wording or variant.
CHECK = "check retellings"
NOTES = "notes"
RETELLINGS = "retellings"
JUDGEMENTS = "judge retellings"

# `unjudged`: no usable judgement. `unanswered`: no reply to the notes or the retelling.
type State = Literal["judged", "unjudged", "unusable", "unanswered"]


class Case(Record):
    """A passage with its gist: what a reader who followed it tells from memory."""

    name: str
    language: Language
    tier: Tier
    text: TextKind
    # Whether the reader for the judge is an adult.
    adult: bool
    gist: str
    passage: str

    @property
    def reader(self) -> str:
        if self.adult:
            return "an adult"
        return f"a reader {ages_of(*ages_of_tier(self.tier))}"


class EssayFile(Record):
    language: Language
    tier: Tier
    text: TextKind
    adult: bool
    gist: str


def load_cases(passages: Path, essays: Path, names: tuple[str, ...] = ()) -> tuple[Case, ...]:
    """The passages and the essays, or the named ones, in the order of their names."""
    held = [
        Case(
            name=one.name,
            language=one.language,
            tier=one.tier,
            text=one.text,
            adult=False,
            gist=one.gist,
            passage=one.whole,
        )
        for one in load_passages(passages)
    ]
    for directory in sorted(path for path in essays.iterdir() if path.is_dir()):
        file = EssayFile.model_validate_json(read(directory / "case.json"))
        held.append(
            Case.model_validate(
                file.model_dump()
                | {"name": directory.name, "passage": read(directory / "passage.txt")}
            )
        )
    found = sorted(case.name for case in held)
    unknown = set(names) - set(found)
    if unknown:
        raise ValueError(f"no such passage: {', '.join(sorted(unknown))}; there are: {found}")
    return tuple(
        sorted(
            (case for case in held if not names or case.name in names), key=lambda case: case.name
        )
    )


class Pair(Record):
    """A retelling with known answers."""

    reader: str
    key: str
    notes: str
    text: str
    main: bool
    connected: bool
    suits: bool
    adds: bool

    @property
    def notes_material(self) -> str:
        return tagged("notes", self.notes)

    @property
    def expected(self) -> Judged:
        return Judged(
            because="The key of the pair.",
            main=self.main,
            connected=self.connected,
            suits=self.suits,
            adds=self.adds,
        )


class _Pairs(Record):
    pairs: tuple[Pair, ...]


def load_pairs(path: Path) -> tuple[Pair, ...]:
    return _Pairs.model_validate_json(f'{{"pairs": {read(path)}}}').pairs


@dataclass(frozen=True)
class JudgeCheck:
    pairs: int = 0
    # The pairs on which the judge was right, by answer.
    right: tuple[int, int, int, int] = (0, 0, 0, 0)
    unanswered: int = 0


def judge_passes(check: JudgeCheck) -> bool:
    held, whole = LEAST_RIGHT
    return check.pairs > 0 and all(whole * right >= held * check.pairs for right in check.right)


@dataclass(frozen=True)
class Noted:
    """The notes of one case in one wording and repetition."""

    state: Literal["ok", "unusable", "unanswered"]
    # All notes, and those that the core server would have retold.
    notes: StoryNotes | None = None
    retold: StoryNotes | None = None
    # The events and characters without their quote in the passage.
    left_out: int = 0
    reason: str = ""


@dataclass(frozen=True)
class Retold:
    case: Case
    variant: Variant
    repetition: int
    state: State = "unanswered"
    text: str = ""
    judgement: Judged | None = None
    # Why a retelling is not usable.
    reason: str = ""

    @property
    def fits(self) -> bool:
        return self.judgement is not None and self.judgement.fits

    @property
    def adds(self) -> bool:
        return self.judgement is not None and self.judgement.adds


def no_reply(row: Row) -> bool:
    return row.status in NO_ANSWER or row.status == "other_model"


def in_passage(quote: str, passage: str) -> bool:
    words: Words = [(word, None) for word in quoted_words(passage)]
    return quote_start(quote, [words])[0]


def noted(case: Case, row: Row) -> Noted:
    """The notes as the core server would take and retell them."""
    if no_reply(row):
        return Noted("unanswered")
    written = row.parsed(note_settings.StoryNotes)
    if written is None:
        return Noted("unusable", reason=row.status)
    response = checked_notes(NotesWritten(written, row.served_model))
    if isinstance(response, BrokenOutput):
        return Noted("unusable", reason="; ".join(response.rules))
    notes = response.notes
    retold = StoryNotes(
        events=[one for one in notes.events if in_passage(one.quote, case.passage)],
        characters=[one for one in notes.characters if in_passage(one.quote, case.passage)],
        open_questions=[],
    )
    all_notes = len(notes.events) + len(notes.characters)
    kept = len(retold.events) + len(retold.characters)
    if not kept:
        return Noted("unusable", notes, left_out=all_notes, reason="no note to retell")
    return Noted("ok", notes, retold, all_notes - kept)


def retold_of(held: Retold, row: Row) -> tuple[Retold, str]:
    """The retelling as the worker would take it."""
    if no_reply(row):
        return replace(held, state="unanswered"), ""
    written = row.parsed(Answer)
    if written is None:
        return replace(held, state="unusable", reason=row.status), ""
    response = checked_retelling(Told(written.text, row.served_model))
    if isinstance(response, BrokenOutput):
        return replace(held, state="unusable", reason="; ".join(response.rules)), ""
    return replace(held, state="unjudged", text=response.text), response.text


@dataclass
class RetellingResults:
    bound: float
    cases: Sequence[Case] = ()
    check: JudgeCheck = field(default_factory=JudgeCheck)
    notes: dict[tuple[str, Wording, int], Noted] = field(default_factory=dict)
    retold: list[Retold] = field(default_factory=list)
    # The answered requests, with their step.
    rows: list[tuple[str, Row]] = field(default_factory=list)
    spent: float = 0.0
    stopped: bool = False
    # What the service said to a request that it rejected.
    rejected: str = ""
    failures: list[Row] = field(default_factory=list)

    def of(self, variant: Variant) -> list[Retold]:
        return [one for one in self.retold if one.variant == variant]

    def count(self, state: State, variant: Variant) -> int:
        return sum(one.state == state for one in self.of(variant))

    def lacking(self, variant: Variant) -> int:
        """The retellings of a variant without a reply or a judgement."""
        return WHOLE_SET - self.count("judged", variant) - self.count("unusable", variant)

    def standing(self, variant: Variant) -> RetellingStanding:
        counted = [one for one in self.of(variant) if one.state in ("judged", "unusable")]
        without_story = [one for one in counted if one.case.text != "tells"]
        adult = [one for one in counted if one.case.adult]
        story = [one for one in counted if one.case.text == "tells"]
        return RetellingStanding(
            fits=sum(one.fits for one in counted),
            counted=len(counted),
            without_story_fits=sum(one.fits for one in without_story),
            without_story=len(without_story),
            adult_fits=sum(one.fits for one in adult),
            adult=len(adult),
            story_fits=sum(one.fits for one in story),
            story=len(story),
            adds=sum(one.adds for one in counted),
            usable=sum(one.state == "judged" for one in counted),
            answers=len(counted),
        )

    @property
    def complete(self) -> bool:
        return (
            judge_passes(self.check)
            and not self.stopped
            and not self.rejected
            and all(decides(self.lacking(variant)) for variant in VARIANTS)
        )

    def failed(self, variant: Variant) -> tuple[Part, ...]:
        return failed_parts(self.standing(variant), self.standing("present"))

    def decision(self) -> Choice | None:
        """The candidate that the rule chooses, or None where nothing is decided."""
        if not self.complete:
            return None
        return choice(
            retelling_holds=not self.failed("retelling"),
            both_holds=not self.failed("both"),
            retelling_fits=self.standing("retelling").fits,
            both_fits=self.standing("both").fits,
        )


class RetellingEvaluation:
    def __init__(self, session: Session, cases: Sequence[Case], pairs: Sequence[Pair]) -> None:
        self.session: Session = session
        self.cases: Sequence[Case] = cases
        self.pairs: Sequence[Pair] = pairs
        self.results: RetellingResults = RetellingResults(bound=session.bound, cases=cases)

    async def ask(self, step: str, request: Request, repetition: int = 1) -> Row:
        row = await self.session.ask(step, request, repetition)
        if row.status not in NO_ANSWER:
            self.results.rows.append((step, row))
        return row

    async def judged(self, step: str, content: str) -> Judged | None:
        row = await self.ask(step, judging(content))
        return row.parsed(Judged)

    async def test_judge(self) -> bool:
        async def one(place: int, pair: Pair) -> tuple[int, Judged | None]:
            content = judged_content(pair.reader, pair.key, pair.notes_material, pair.text)
            return place, await self.judged(CHECK, content)

        done = dict(await together([one(place, pair) for place, pair in enumerate(self.pairs)]))
        said = [(pair.expected, done.get(place)) for place, pair in enumerate(self.pairs)]
        main, connected, suits, adds = (
            sum(
                answer is not None and getattr(answer, name) is getattr(expected, name)
                for expected, answer in said
            )
            for name in ANSWERS
        )
        self.results.check = JudgeCheck(
            pairs=len(self.pairs),
            right=(main, connected, suits, adds),
            unanswered=sum(answer is None for _, answer in said),
        )
        return not self.session.stopped and judge_passes(self.results.check)

    async def note(
        self, case: Case, wording: Wording, repetition: int
    ) -> tuple[tuple[str, Wording, int], Noted]:
        request = Request(
            note_settings.DEFAULT_MODEL,
            note_settings.EFFORT,
            notes_instructions(wording, case.language),
            notes_material(case.language, case.passage),
            note_settings.StoryNotes,
            note_settings.MAX_TOKENS,
        )
        row = await self.ask(f"{NOTES} {wording}", request, repetition)
        return (case.name, wording, repetition), noted(case, row)

    async def retelling(self, place: int, held: Retold) -> tuple[int, Retold]:
        case, variant = held.case, held.variant
        notes = self.results.notes.get((case.name, NOTES_OF[variant], held.repetition))
        if notes is None or notes.state == "unanswered":
            return place, held
        if notes.retold is None:
            return place, replace(held, state="unusable", reason=notes.reason)
        instructions, material = retelling_asked(
            variant, case.language, notes.retold, ages_of_tier(case.tier)
        )
        request = Request(DEFAULT_MODEL, EFFORT, instructions, material, Answer, MAX_TOKENS)
        row = await self.ask(f"{RETELLINGS} {variant}", request, held.repetition)
        return place, retold_of(held, row)[0]

    async def judgement(self, place: int, held: Retold) -> tuple[int, Retold]:
        notes = self.results.notes[held.case.name, NOTES_OF[held.variant], held.repetition]
        if notes.retold is None:
            return place, held
        content = judged_content(
            held.case.reader,
            held.case.gist,
            judged_notes(held.case.language, notes.retold),
            held.text,
        )
        answer = await self.judged(f"{JUDGEMENTS} {held.variant}", content)
        if answer is None:
            return place, held
        return place, replace(held, state="judged", judgement=answer)

    async def run(self) -> RetellingResults:
        if await self.test_judge():
            self.results.notes = dict(
                await together(
                    [
                        self.note(case, wording, repetition)
                        for repetition in range(1, REPETITIONS + 1)
                        for case in self.cases
                        for wording in WORDINGS
                    ]
                )
            )
            retold = dict(
                enumerate(
                    Retold(case, variant, repetition)
                    for repetition in range(1, REPETITIONS + 1)
                    for case in self.cases
                    for variant in VARIANTS
                )
            )
            retold.update(
                await together([self.retelling(place, held) for place, held in retold.items()])
            )
            retold.update(
                await together(
                    [
                        self.judgement(place, held)
                        for place, held in retold.items()
                        if held.state == "unjudged"
                    ]
                )
            )
            self.results.retold = list(retold.values())
        self.results.spent = self.session.spent
        self.results.stopped = self.session.stopped
        self.results.rejected = self.session.rejected
        self.results.failures = self.session.failures()
        return self.results


async def evaluate_retellings(
    session: Session, cases: Sequence[Case], pairs: Sequence[Pair]
) -> RetellingResults:
    return await RetellingEvaluation(session, cases, pairs).run()
