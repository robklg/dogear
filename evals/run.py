"""The order of the requests of a run, and what came of them.

The judge is tested first. Then each model writes its notes, and the checks go
round by round, so that a run that stops at its bound compares equals.
"""

import asyncio
import statistics
from collections.abc import Coroutine, Sequence
from dataclasses import dataclass, field

from evals.cases import JudgePair, Kind, Language, Summary, Text
from evals.decision import (
    ENOUGH,
    REPETITIONS_NEEDED,
    Standing,
    decide,
    majority,
    taking_part,
)
from evals.instructions import (
    CONCERNS,
    COVERED,
    LANGUAGES,
    MODES,
    NOTES,
    SAME,
    CheckAnswer,
    Covered,
    Mode,
    Notes,
    QuestionLanguages,
    YesNo,
    check_content,
    check_instructions,
    covered_content,
    notes_content,
    pair,
)
from evals.instructions import LANGUAGE_NAMES as NAMES
from evals.models import CANDIDATES, HAIKU, JUDGE, OPUS, SONNET, Request
from evals.scoring import Score, overlaps, score
from evals.session import BoundReachedError, Row, Session

REPETITIONS = 3
# Each model writes its notes twice.
SAMPLES = 2
# Room for what a model thinks and for its answer.
MAX_TOKENS = 8000
JUDGE_TOKENS = 4000


@dataclass(frozen=True)
class Configuration:
    name: str
    checker: str
    notes: str
    # In the mixed order the check gets the notes of its session; check-first does not.
    mixed: bool


def short(model: str) -> str:
    return model.split("-")[1]


CONFIGURATIONS = (
    *(Configuration(f"mixed {short(model)}", model, model, mixed=True) for model in CANDIDATES),
    *(
        Configuration(f"check-first {short(model)}", model, model, mixed=False)
        for model in CANDIDATES
    ),
    *(
        Configuration(f"haiku notes, {short(model)} check", model, HAIKU, mixed=True)
        for model in (SONNET, OPUS)
    ),
)


@dataclass(frozen=True)
class Checked:
    """One repetition of one case. No row where the notes of the check are missing."""

    text: str
    kind: Kind
    row: Row | None
    score: Score | None


type Rounds = list[list[Checked]]


@dataclass(frozen=True)
class Case:
    """One repetition of one summary of a text."""

    text: Text
    summary: Summary
    repetition: int


def cases_of(rounds: Rounds) -> dict[tuple[str, Kind], list[Score]]:
    held: dict[tuple[str, Kind], list[Score]] = {}
    for checks in rounds:
        for checked in checks:
            scores = held.setdefault((checked.text, checked.kind), [])
            if checked.score:
                scores.append(checked.score)
    return held


def found_by_case(rounds: Rounds) -> dict[tuple[str, Kind], bool]:
    """Each case with a fault that has a score, and whether the fault was found."""
    outcomes: dict[tuple[str, Kind], bool] = {}
    for case, scores in cases_of(rounds).items():
        found = majority([one.found for one in scores if one.found is not None])
        if found is not None:
            outcomes[case] = found
    return outcomes


def seconds_of(rounds: Rounds) -> list[float]:
    return [one.row.seconds for checks in rounds for one in checks if one.row and one.score]


def mean(values: Sequence[float]) -> float:
    return statistics.fmean(values) if values else 0.0


def standing(
    name: str, rounds: Rounds, notes_cost: float, only: set[tuple[str, Kind]] | None = None
) -> Standing:
    """What a configuration did, on all cases or on those of `only`."""
    if only is not None:
        rounds = [[one for one in checks if (one.text, one.kind) in only] for checks in rounds]
    cases = cases_of(rounds).values()
    found = found_by_case(rounds)
    seconds = seconds_of(rounds)
    return Standing(
        name=name,
        found=sum(found.values()),
        faults=len(found),
        accused=sum(majority([one.accused for one in scores]) or False for scores in cases),
        needless=sum(majority([one.needless for one in scores]) or False for scores in cases),
        seconds=statistics.median(seconds) if seconds else 0.0,
        cost=notes_cost
        + mean([one.row.cost for checks in rounds for one in checks if one.row and one.score]),
    )


@dataclass(frozen=True)
class Choice:
    """What the decision rule chooses from."""

    standings: list[Standing]
    # The configurations with too few answers.
    left_out: list[str]
    cases: int


@dataclass
class Results:
    bound: float
    judged: tuple[int, int] = (0, 0)
    # The pairs on which the judge gave no answer.
    unanswered: int = 0
    # What the service said to a request that it rejected.
    rejected: str = ""
    # The complete repetitions of each configuration.
    checks: dict[str, Rounds] = field(default_factory=dict)
    # The notes requests of each model.
    notes: dict[str, dict[str, Row]] = field(default_factory=dict)
    # The essential points that the notes of each model hold, and how many there were.
    coverage: dict[str, tuple[int, int]] = field(default_factory=dict)
    winner: Configuration | None = None
    without_earlier: Rounds = field(default_factory=list)
    # The questions in the right languages for each mode, and how many there were.
    languages: dict[Mode, tuple[int, int]] = field(default_factory=dict)
    spent: float = 0.0
    stopped: bool = False
    failures: list[Row] = field(default_factory=list)

    def notes_cost(self, model: str) -> float:
        """The mean cost of the notes of one reading session."""
        return mean([row.cost for row in self.notes.get(model, {}).values() if row.status == "ok"])

    def repetitions(self) -> int:
        return max((len(rounds) for rounds in self.checks.values()), default=0)

    def choice(self) -> Choice:
        """The configurations with enough answers, on the cases that all of them answered."""
        held = {name: cases_of(rounds) for name, rounds in self.checks.items() if rounds}
        answered = {
            name: {case for case, scores in cases.items() if len(scores) >= ENOUGH}
            for name, cases in held.items()
        }
        names, common = taking_part(answered, max(map(len, held.values()), default=0))
        standings = [
            standing(one.name, self.checks[one.name], self.notes_cost(one.notes), common)
            for one in CONFIGURATIONS
            if one.name in names
        ]
        return Choice(standings, [name for name in held if name not in names], len(common))

    def standings(self) -> list[Standing]:
        return [
            standing(one.name, self.checks[one.name], self.notes_cost(one.notes))
            for one in CONFIGURATIONS
            if self.checks.get(one.name)
        ]


class AskedJudge:
    def __init__(self, session: Session) -> None:
        self.session: Session = session

    async def ask(self, instructions: str, content: str) -> bool | None:
        request = Request(JUDGE, "low", instructions, content, YesNo, JUDGE_TOKENS)
        answer = (await self.session.ask("judge", request)).parsed(YesNo)
        return None if answer is None else answer.yes

    async def same(self, first: str, second: str) -> bool | None:
        return await self.ask(SAME, pair(first, second))

    async def concerns(self, question: str, matter: str) -> bool | None:
        return await self.ask(CONCERNS, pair(question, matter, ("question", "matter")))


class Evaluation:
    def __init__(self, session: Session, texts: Sequence[Text]) -> None:
        self.session: Session = session
        self.texts: Sequence[Text] = texts
        self.judge: AskedJudge = AskedJudge(session)
        self.results: Results = Results(bound=session.bound)

    async def together[Done](self, tasks: Sequence[Coroutine[object, object, Done]]) -> list[Done]:
        """Run the tasks, and leave out those that the bound stopped."""

        async def one(task: Coroutine[object, object, Done]) -> list[Done]:
            try:
                return [await task]
            except BoundReachedError:
                return []

        return [done for held in await asyncio.gather(*map(one, tasks)) for done in held]

    async def test_judge(self, pairs: Sequence[JudgePair]) -> bool:
        answers = await self.together([self.judge.same(one.a, one.b) for one in pairs])
        right = sum(answer is one.same for answer, one in zip(answers, pairs, strict=False))
        self.results.judged = (right, len(pairs))
        self.results.unanswered = sum(answer is None for answer in answers)
        return not self.session.stopped and 10 * right >= 9 * len(pairs)

    async def session_notes(
        self, model: str, language: Language, passage: str, earlier: Notes | None, sample: int
    ) -> Row:
        request = Request(
            model,
            "medium",
            NOTES.format(book=NAMES[language]),
            notes_content(passage, earlier),
            Notes,
            MAX_TOKENS,
        )
        return await self.session.ask(f"notes {short(model)}", request, sample)

    async def both_notes(
        self, model: str, text: Text, sample: int
    ) -> tuple[Notes | None, Notes | None]:
        rows = self.results.notes.setdefault(model, {})
        row = await self.session_notes(model, text.language, text.session_1, None, sample)
        rows[row.key] = row
        first = row.parsed(Notes)
        if first is None:
            return None, None
        row = await self.session_notes(model, text.language, text.session_2, first, sample)
        rows[row.key] = row
        return first, row.parsed(Notes)

    async def check(
        self,
        configuration: Configuration,
        case: Case,
        *,
        mode: Mode = "own",
        earlier: bool = True,
    ) -> tuple[Row | None, CheckAnswer | None]:
        text, summary = case.text, case.summary
        sample = (case.repetition - 1) % SAMPLES + 1
        if earlier:
            before, current = await self.both_notes(configuration.notes, text, sample)
            if before is None or (configuration.mixed and current is None):
                return None, None
        else:
            before = current = None
            if configuration.mixed:
                row = await self.session_notes(
                    configuration.notes, text.language, text.session_2, None, sample
                )
                current = row.parsed(Notes)
                if current is None:
                    return None, None
        request = Request(
            configuration.checker,
            "medium",
            check_instructions(text.language, summary.language, mode),
            check_content(
                text.session_2, summary.text, before, current if configuration.mixed else None
            ),
            CheckAnswer,
            MAX_TOKENS,
        )
        row = await self.session.ask(f"check {configuration.name}", request, case.repetition)
        return row, row.parsed(CheckAnswer)

    async def scored(
        self, configuration: Configuration, case: Case, *, earlier: bool = True
    ) -> Checked:
        row, answer = await self.check(configuration, case, earlier=earlier)
        held = await score(case.text, case.summary, answer, self.judge) if answer else None
        return Checked(case.text.name, case.summary.kind, row, held)

    async def round(
        self, configurations: Sequence[Configuration], repetition: int, *, earlier: bool = True
    ) -> list[list[Checked]] | None:
        """One repetition of every case, or None when the bound stopped it."""
        checks = await self.together(
            [
                self.scored(one, Case(text, summary, repetition), earlier=earlier)
                for one in configurations
                for text in self.texts
                for summary in text.summaries
            ]
        )
        if self.session.stopped:
            return None
        size = len(checks) // len(configurations)
        return [checks[start : start + size] for start in range(0, len(checks), size)]

    async def write_notes(self) -> None:
        _ = await self.together(
            [
                self.both_notes(model, text, sample)
                for sample in range(1, SAMPLES + 1)
                for model in CANDIDATES
                for text in self.texts
            ]
        )

    async def run_checks(self) -> None:
        self.results.checks = {one.name: [] for one in CONFIGURATIONS}
        for repetition in range(1, REPETITIONS + 1):
            done = await self.round(CONFIGURATIONS, repetition)
            if done is None:
                return
            for one, checks in zip(CONFIGURATIONS, done, strict=True):
                self.results.checks[one.name].append(checks)

    async def covered(self, model: str, text: Text, sample: int) -> tuple[str, int, int]:
        _, notes = await self.both_notes(model, text, sample)
        if notes is None:
            return model, 0, 0
        missed = [
            (number, point.statement)
            for number, point in enumerate(text.essential_points, start=1)
            if not any(
                overlaps(held.quote, point.quote, text.session_2) for held in notes.key_points
            )
        ]
        total = len(text.essential_points)
        if not missed:
            return model, total, total
        request = Request(
            JUDGE, "low", COVERED, covered_content(missed, notes), Covered, JUDGE_TOKENS
        )
        answer = (await self.session.ask("judge notes", request)).parsed(Covered)
        if answer is None:
            return model, 0, 0
        said = set(answer.numbers) & {number for number, _ in missed}
        return model, total - len(missed) + len(said), total

    async def cover(self) -> None:
        counts = await self.together(
            [
                self.covered(model, text, sample)
                for model in CANDIDATES
                for text in self.texts
                for sample in range(1, SAMPLES + 1)
            ]
        )
        # A part of the counts would favour the notes that need no judge.
        if self.session.stopped:
            return
        for model in CANDIDATES:
            held = [(found, total) for name, found, total in counts if name == model]
            self.results.coverage[model] = (
                sum(found for found, _ in held),
                sum(total for _, total in held),
            )

    async def question_languages(
        self, winner: Configuration, case: Case, mode: Mode
    ) -> tuple[Mode, int, int]:
        _, answer = await self.check(winner, case, mode=mode)
        own, book = case.summary.language, case.text.language
        expected = {"own": (own, own), "mixed": (own, book), "book": (book, book)}[mode]
        right = total = 0
        for question in answer.questions if answer else ():
            content = "\n".join([question.question, *question.options])
            request = Request(JUDGE, "low", LANGUAGES, content, QuestionLanguages, JUDGE_TOKENS)
            named = (await self.session.ask("judge languages", request)).parsed(QuestionLanguages)
            if named:
                total += 1
                right += (named.question, named.options) == expected
        return mode, right, total

    async def follow_up(self, winner: Configuration) -> None:
        for repetition in range(1, REPETITIONS + 1):
            done = await self.round([winner], repetition, earlier=False)
            if done is None:
                return
            self.results.without_earlier.extend(done)
        counts = await self.together(
            [
                self.question_languages(winner, Case(text, summary, repetition), mode)
                for mode in MODES
                for text in self.texts
                for summary in text.summaries
                if summary.fault and summary.language != text.language
                for repetition in range(1, REPETITIONS + 1)
            ]
        )
        for mode in MODES:
            held = [(right, total) for name, right, total in counts if name == mode]
            self.results.languages[mode] = (
                sum(right for right, _ in held),
                sum(total for _, total in held),
            )

    async def run(self, pairs: Sequence[JudgePair]) -> Results:
        if await self.test_judge(pairs):
            await self.write_notes()
            await self.run_checks()
            await self.cover()
            enough = self.results.repetitions() >= REPETITIONS_NEEDED
            chosen = decide(self.results.choice().standings) if enough else None
            if chosen:
                self.results.winner = next(one for one in CONFIGURATIONS if one.name == chosen.name)
                await self.follow_up(self.results.winner)
        self.results.spent = self.session.spent
        self.results.stopped = self.session.stopped
        self.results.rejected = self.session.rejected
        self.results.failures = self.session.failures()
        return self.results


async def evaluate(session: Session, texts: Sequence[Text], pairs: Sequence[JudgePair]) -> Results:
    return await Evaluation(session, texts).run(pairs)
