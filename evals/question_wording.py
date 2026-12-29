"""The evaluation of the rewording of questions: its cases, its requests and a run.

The judges are checked first. Then come the questions as the worker asks them
in the other language, the rewording of each answer by each candidate, and the
judgements, so that a run that stops at its bound compares equals.
"""

import hashlib
import math
import statistics
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from dogear_derived.tiers import ages_of
from dogear_domain.accounts import Tier
from dogear_worker import rewording_instructions as rewording
from dogear_worker import rubrics
from dogear_worker.assessment import (
    REWORDING_SECONDS,
    assessed_material,
    checked,
    rewording_asked,
    usable_rewordings,
    with_rewordings,
)
from dogear_worker.check_format import Check
from dogear_worker.ports import BrokenOutput, CheckWritten
from dogear_worker_contract.assessment import AskedQuestion, AssessmentRequest, AssessmentResponse
from evals.basic_questions import load_passages
from evals.cases import ROOT, Language, Record, load_texts, read
from evals.models import HAIKU, SONNET, Effort, Request
from evals.question_wording_decision import (
    DIRECTIONS,
    WHOLE_SET,
    Direction,
    Part,
    Standing,
    Wording,
    choose,
    decides,
    failed_parts,
    judge_passes,
)
from evals.question_wording_instructions import (
    BATCH,
    PAIR_BATCH,
    Compared,
    Comparisons,
    Judged,
    Judgements,
    judging_meaning,
    judging_wording,
)
from evals.session import NO_ANSWER, Row, Session, together
from evals.story_cases import load_stories

PAIRS_FILE = ROOT / "question-wording-judge-pairs.json"
REPETITIONS = 2
BASIC = 3
INFERENTIAL = 2
# The tier of a session of `stories/` and `texts/`, which name none.
SESSION_TIER: Tier = "explorer"
# The language of the questions for a book of each language.
OWN: dict[Direction, Direction] = {"nl": "en", "en": "nl"}
# The labels of the requests in the journal.
CHECK = "check judges"
QUESTIONS = "questions"
REWORDINGS = "rewordings"
WORDING = "judge wording"
MEANING = "judge meaning"
PRESENT = "present"
SLOW = "slower than the worker waits"

# A question as a judge sees it: its text and its options.
type Text = tuple[str, tuple[str, ...]]


@dataclass(frozen=True)
class Candidate:
    name: str
    model: str
    effort: Effort


CANDIDATES = (
    Candidate("haiku, medium", HAIKU, "medium"),
    Candidate("sonnet, low", SONNET, "low"),
    Candidate("sonnet, medium", SONNET, "medium"),
)


@dataclass(frozen=True)
class Case:
    """One invented passage of a reading session, with the tier that its questions are for."""

    name: str
    language: Direction
    tier: Tier
    passage: str

    def request(self) -> AssessmentRequest:
        youngest, oldest = ages_of(self.tier)
        return AssessmentRequest(
            language=self.language,
            passage=[self.passage],
            earlier=[],
            absent_before=False,
            summary=None,
            own_language=OWN[self.language],
            youngest=youngest,
            oldest=oldest,
            basic_questions=BASIC,
            inferential_questions=INFERENTIAL,
        )


def _direction(language: Language) -> Direction | None:
    return language if language in DIRECTIONS else None


@dataclass(frozen=True)
class _Source:
    """A passage, a story or a text of the other sets, with its parts by their name."""

    name: str
    language: Language
    tier: Tier
    parts: dict[str, str]


def load_cases(
    passages: Path, stories: Path, texts: Path, names: tuple[str, ...] = ()
) -> tuple[Case, ...]:
    """The halves of the passages and the sessions of the stories and the texts, in Dutch and
    English, or those of the named directories, in the order of their names."""
    sources = [
        _Source(one.name, one.language, one.tier, {"half-1": one.half_1, "half-2": one.half_2})
        for one in load_passages(passages)
    ]
    sources += [
        _Source(
            one.name,
            one.language,
            SESSION_TIER,
            {f"session-{at}": text for at, text in enumerate(one.sessions, start=1)},
        )
        for one in load_stories(stories)
    ]
    sources += [
        _Source(
            one.name,
            one.language,
            SESSION_TIER,
            {"session-1": one.session_1, "session-2": one.session_2},
        )
        for one in load_texts(texts)
    ]
    found = sorted(one.name for one in sources if _direction(one.language))
    unknown = set(names) - set(found)
    if unknown:
        raise ValueError(f"no such text: {', '.join(sorted(unknown))}; there are: {found}")
    held = [
        Case(f"{one.name}/{part}", direction, one.tier, passage)
        for one in sources
        for part, passage in one.parts.items()
        if (direction := _direction(one.language)) and (not names or one.name in names)
    ]
    return tuple(sorted(held, key=lambda case: case.name))


class ShownQuestion(Record):
    question: str
    options: tuple[str, str, str]

    @property
    def text(self) -> Text:
        return self.question, self.options


class WordingPair(Record):
    """A question of which it is known whether its wording is natural."""

    book: Direction
    own: Direction
    question: str
    options: tuple[str, str, str]
    natural: bool


class MeaningPair(Record):
    """A question before and after, of which it is known whether it stayed the same."""

    own: Direction
    before: ShownQuestion
    after: ShownQuestion
    same: bool


class Pairs(Record):
    wording: tuple[WordingPair, ...]
    meaning: tuple[MeaningPair, ...]


def load_pairs(path: Path) -> Pairs:
    return Pairs.model_validate_json(read(path))


@dataclass(frozen=True)
class JudgeCheck:
    """The pairs on which each judge was right, and all its pairs."""

    wording: dict[Direction, tuple[int, int]] = field(default_factory=dict)
    meaning: tuple[int, int] = (0, 0)
    unanswered: int = 0

    @property
    def passes(self) -> bool:
        wording = all(judge_passes(*self.wording.get(own, (0, 0))) for own in DIRECTIONS)
        return wording and judge_passes(*self.meaning)


def no_reply(row: Row) -> bool:
    return row.status in NO_ANSWER or row.status == "other_model"


def text_of(asked: AskedQuestion) -> Text:
    return asked.question, tuple(asked.options)


@dataclass(frozen=True)
class Written:
    """The answer of `present` to one case in one repetition, as the worker would take it."""

    case: Case
    repetition: int
    state: Literal["ok", "unusable", "unanswered"] = "unanswered"
    response: AssessmentResponse | None = None
    # Why an answer is not usable.
    reason: str = ""

    @property
    def questions(self) -> tuple[AskedQuestion, ...]:
        if self.response is None:
            return ()
        return (*self.response.basic_questions, *self.response.inferential_questions)


def written_of(case: Case, repetition: int, row: Row) -> Written:
    if no_reply(row):
        return Written(case, repetition)
    parsed = row.parsed(Check)
    if parsed is None:
        return Written(case, repetition, "unusable", reason=row.status)
    response = checked(case.request(), CheckWritten(parsed, row.served_model))
    if isinstance(response, BrokenOutput):
        return Written(case, repetition, "unusable", reason="; ".join(response.rules))
    return Written(case, repetition, "ok", response)


@dataclass(frozen=True)
class Reworded:
    """The rewording of one answer by one candidate, as the worker would take it."""

    written: Written
    candidate: Candidate
    state: Literal["usable", "unusable", "unanswered"] = "unanswered"
    # What the worker would answer with: the first questions where the rewording is not usable.
    questions: tuple[AskedQuestion, ...] = ()
    seconds: float = 0.0
    cost: float = 0.0
    reason: str = ""

    @property
    def changed(self) -> list[tuple[Text, Text]]:
        """Each question that differs from the one before, with that one."""
        if self.state == "unanswered":
            return []
        pairs = zip(self.written.questions, self.questions, strict=True)
        return [
            (text_of(before), text_of(after))
            for before, after in pairs
            if text_of(before) != text_of(after)
        ]


def reworded_of(written: Written, candidate: Candidate, row: Row) -> Reworded:
    if no_reply(row) or written.response is None:
        return Reworded(written, candidate, cost=row.cost)
    first = written.questions
    parsed = row.parsed(rewording.Reworded)
    if parsed is None:
        return Reworded(written, candidate, "unusable", first, cost=row.cost, reason=row.status)
    if row.seconds > REWORDING_SECONDS:
        return Reworded(written, candidate, "unusable", first, cost=row.cost, reason=SLOW)
    usable = usable_rewordings(written.response, parsed.items)
    after = with_rewordings(written.response, usable)
    questions = (*after.basic_questions, *after.inferential_questions)
    if len(usable) < len(first):
        reason = f"{len(first) - len(usable)} questions outside the format"
        return Reworded(written, candidate, "unusable", questions, cost=row.cost, reason=reason)
    return Reworded(written, candidate, "usable", questions, row.seconds, row.cost)


def asking(case: Case) -> Request:
    """The request of the assessment worker, at its first attempt."""
    request = case.request()
    return Request(
        rubrics.DEFAULT_MODEL,
        rubrics.EFFORT,
        rubrics.instructions_for(request),
        assessed_material(request),
        Check,
        rubrics.MAX_TOKENS,
    )


def rewording_request(candidate: Candidate, written: Written) -> Request:
    """The request of the worker for a rewording, with the model and effort of a candidate."""
    instructions, material = rewording_asked(written.case.request(), written.questions)
    return Request(
        candidate.model,
        candidate.effort,
        instructions,
        material,
        rewording.Reworded,
        rewording.MAX_TOKENS,
    )


@dataclass
class WordingResults:
    bound: float
    cases: Sequence[Case] = ()
    check: JudgeCheck = field(default_factory=JudgeCheck)
    written: list[Written] = field(default_factory=list)
    reworded: list[Reworded] = field(default_factory=list)
    # The judgement of each question, by the language of its book and its text.
    judgements: dict[tuple[Direction, Text], Judged] = field(default_factory=dict)
    comparisons: dict[tuple[Direction, Text, Text], Compared] = field(default_factory=dict)
    # The answered requests, with their step.
    rows: list[tuple[str, Row]] = field(default_factory=list)
    spent: float = 0.0
    stopped: bool = False
    # What the service said to a request that it rejected.
    rejected: str = ""
    failures: list[Row] = field(default_factory=list)

    def of(self, candidate: Candidate) -> list[Reworded]:
        return [one for one in self.reworded if one.candidate == candidate]

    def judgements_of(
        self, direction: Direction, questions: Sequence[AskedQuestion]
    ) -> list[Judged] | None:
        """The judgement of each question, or None where one lacks it."""
        held = [self.judgements.get((direction, text_of(asked))) for asked in questions]
        judged = [one for one in held if one is not None]
        return judged if len(judged) == len(held) else None

    def comparisons_of(self, one: Reworded) -> list[Compared] | None:
        """The judgement of each changed question, or None where one lacks it."""
        direction = one.written.case.language
        held = [self.comparisons.get((direction, before, after)) for before, after in one.changed]
        judged = [each for each in held if each is not None]
        return judged if len(judged) == len(held) else None

    def judged_written(self) -> list[tuple[Written, list[Judged]]]:
        held = ((one, self.judgements_of(one.case.language, one.questions)) for one in self.written)
        return [(one, judgements) for one, judgements in held if one.state == "ok" and judgements]

    def judged_reworded(
        self, candidate: Candidate
    ) -> list[tuple[Reworded, list[Judged], list[Compared]]]:
        """The answers of a candidate that count: with a reply and every judgement."""
        held: list[tuple[Reworded, list[Judged], list[Compared]]] = []
        for one in self.of(candidate):
            if one.state == "unanswered":
                continue
            judgements = self.judgements_of(one.written.case.language, one.questions)
            comparisons = self.comparisons_of(one)
            if judgements and comparisons is not None:
                held.append((one, judgements, comparisons))
        return held

    def present(self) -> Wording:
        held = self.judged_written()
        return _wording([(one.case.language, judgements) for one, judgements in held])

    def standing(self, candidate: Candidate) -> Standing:
        held = self.judged_reworded(candidate)
        replied = [one for one in self.of(candidate) if one.state != "unanswered"]
        waits = [one.seconds for one in replied if one.state == "usable"]
        return Standing(
            name=candidate.name,
            wording=_wording(
                [(one.written.case.language, judgements) for one, judgements, _ in held]
            ),
            changed=sum(not each.same for _, _, comparisons in held for each in comparisons),
            asked=len(replied),
            usable=len(waits),
            median_ms=math.ceil(1000 * statistics.median(waits)) if waits else None,
            cost=sum(one.cost for one in self.of(candidate)),
        )

    def _unusable_written(self) -> int:
        return sum(one.state == "unusable" for one in self.written)

    def lacking(self, candidate: Candidate | None = None) -> int:
        """The answers of `present`, or of a candidate, without a reply or a judgement."""
        counted = self.judged_written() if candidate is None else self.judged_reworded(candidate)
        return WHOLE_SET - self._unusable_written() - len(counted)

    @property
    def complete(self) -> bool:
        return (
            self.check.passes
            and not self.stopped
            and not self.rejected
            and decides(self.lacking())
            and all(decides(self.lacking(candidate)) for candidate in CANDIDATES)
        )

    def failed(self, candidate: Candidate) -> tuple[Part, ...]:
        return failed_parts(self.standing(candidate), self.present())

    def decision(self) -> Candidate | None:
        """The candidate that the rule chooses, or None."""
        standings = [self.standing(candidate) for candidate in CANDIDATES]
        chosen = choose(standings, self.present(), complete=self.complete)
        return next((one for one in CANDIDATES if chosen and one.name == chosen.name), None)


def _wording(judged: Sequence[tuple[Direction, Sequence[Judged]]]) -> Wording:
    return Wording(
        questions={
            direction: sum(len(judgements) for at, judgements in judged if at == direction)
            for direction in DIRECTIONS
        },
        unnatural={
            direction: sum(
                not each.natural
                for at, judgements in judged
                if at == direction
                for each in judgements
            )
            for direction in DIRECTIONS
        },
    )


def _batches[Item](items: set[Item], size: int) -> list[list[Item]]:
    """The items in a fixed order that tells nothing of where they come from."""
    ordered = sorted(items, key=lambda item: hashlib.sha256(repr(item).encode()).hexdigest())
    return [ordered[start : start + size] for start in range(0, len(ordered), size)]


class WordingEvaluation:
    def __init__(self, session: Session, cases: Sequence[Case], pairs: Pairs) -> None:
        self.session: Session = session
        self.cases: Sequence[Case] = cases
        self.pairs: Pairs = pairs
        self.results: WordingResults = WordingResults(bound=session.bound, cases=cases)

    async def ask(self, step: str, request: Request, repetition: int = 1) -> Row:
        row = await self.session.ask(step, request, repetition)
        if row.status not in NO_ANSWER:
            self.results.rows.append((step, row))
        return row

    async def natural(
        self, step: str, book: Direction, own: Direction, texts: Sequence[Text]
    ) -> dict[Text, Judged]:
        """The judgement of each text that the judge answered for."""
        row = await self.ask(step, judging_wording(book, own, texts))
        answer = row.parsed(Judgements)
        said = {one.number: one for one in answer.judgements} if answer else {}
        return {text: said[at] for at, text in enumerate(texts, start=1) if at in said}

    async def same(
        self, step: str, own: Direction, pairs: Sequence[tuple[Text, Text]]
    ) -> dict[tuple[Text, Text], Compared]:
        row = await self.ask(step, judging_meaning(own, pairs))
        answer = row.parsed(Comparisons)
        said = {one.number: one for one in answer.comparisons} if answer else {}
        return {pair: said[at] for at, pair in enumerate(pairs, start=1) if at in said}

    async def _check_wording(self, own: Direction) -> tuple[Direction, int, int, int]:
        pairs = [pair for pair in self.pairs.wording if pair.own == own]
        right = answered = 0
        for book in DIRECTIONS:
            keyed: dict[Text, WordingPair] = {
                (pair.question, pair.options): pair for pair in pairs if pair.book == book
            }
            if not keyed:
                continue
            said = await self.natural(CHECK, book, own, list(keyed))
            answered += len(said)
            right += sum(
                judgement.natural is keyed[text].natural for text, judgement in said.items()
            )
        return own, right, len(pairs), len(pairs) - answered

    async def _check_meaning(self, own: Direction) -> tuple[int, int, int]:
        keyed = {
            (pair.before.text, pair.after.text): pair
            for pair in self.pairs.meaning
            if pair.own == own
        }
        if not keyed:
            return 0, 0, 0
        said = await self.same(CHECK, own, list(keyed))
        right = sum(compared.same is keyed[pair].same for pair, compared in said.items())
        return right, len(keyed), len(keyed) - len(said)

    async def test_judges(self) -> bool:
        wording = await together([self._check_wording(own) for own in DIRECTIONS])
        meaning = await together([self._check_meaning(own) for own in DIRECTIONS])
        self.results.check = JudgeCheck(
            wording={own: (right, pairs) for own, right, pairs, _ in wording},
            meaning=(sum(right for right, _, _ in meaning), sum(pairs for _, pairs, _ in meaning)),
            unanswered=sum(lacking for *_, lacking in wording)
            + sum(lacking for *_, lacking in meaning),
        )
        return not self.session.stopped and self.results.check.passes

    async def write(self, case: Case, repetition: int) -> Written:
        row = await self.ask(QUESTIONS, asking(case), repetition)
        return written_of(case, repetition, row)

    async def reword(self, written: Written, candidate: Candidate) -> Reworded:
        request = rewording_request(candidate, written)
        row = await self.ask(f"{REWORDINGS} {candidate.name}", request, written.repetition)
        return reworded_of(written, candidate, row)

    async def judge_wording(self) -> None:
        """Each text once, whichever variant and however many answers hold it."""
        texts: dict[Direction, set[Text]] = {direction: set() for direction in DIRECTIONS}
        for written in self.results.written:
            texts[written.case.language].update(map(text_of, written.questions))
        for one in self.results.reworded:
            texts[one.written.case.language].update(map(text_of, one.questions))
        judged = await together(
            [
                self._judgements(direction, batch)
                for direction in DIRECTIONS
                for batch in _batches(texts[direction], BATCH)
            ]
        )
        for held in judged:
            self.results.judgements.update(held)

    async def _judgements(
        self, direction: Direction, batch: Sequence[Text]
    ) -> dict[tuple[Direction, Text], Judged]:
        said = await self.natural(WORDING, direction, OWN[direction], batch)
        return {(direction, text): judgement for text, judgement in said.items()}

    async def judge_meaning(self) -> None:
        """Each changed question once. One that stayed as it was is the same without a judge."""
        pairs: dict[Direction, set[tuple[Text, Text]]] = {
            direction: set() for direction in DIRECTIONS
        }
        for one in self.results.reworded:
            pairs[one.written.case.language].update(one.changed)
        judged = await together(
            [
                self._comparisons(direction, batch)
                for direction in DIRECTIONS
                for batch in _batches(pairs[direction], PAIR_BATCH)
            ]
        )
        for held in judged:
            self.results.comparisons.update(held)

    async def _comparisons(
        self, direction: Direction, batch: Sequence[tuple[Text, Text]]
    ) -> dict[tuple[Direction, Text, Text], Compared]:
        said = await self.same(MEANING, OWN[direction], batch)
        return {(direction, before, after): compared for (before, after), compared in said.items()}

    async def run(self) -> WordingResults:
        if await self.test_judges():
            self.results.written = await together(
                [
                    self.write(case, repetition)
                    for repetition in range(1, REPETITIONS + 1)
                    for case in self.cases
                ]
            )
            self.results.reworded = await together(
                [
                    self.reword(written, candidate)
                    for written in self.results.written
                    if written.state == "ok"
                    for candidate in CANDIDATES
                ]
            )
            await self.judge_wording()
            await self.judge_meaning()
        self.results.spent = self.session.spent
        self.results.stopped = self.session.stopped
        self.results.rejected = self.session.rejected
        self.results.failures = self.session.failures()
        return self.results


async def evaluate_question_wording(
    session: Session, cases: Sequence[Case], pairs: Pairs
) -> WordingResults:
    return await WordingEvaluation(session, cases, pairs).run()
