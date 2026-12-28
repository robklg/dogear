"""The evaluation of memory: which one of the earlier reading sessions helps a check most.

The judge is tested first. Then come the questions that each memory gives, and
the checks round by round, so that a run that stops at its bound compares
equals.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Literal

from dogear_worker.story_note_instructions import EFFORT, STORY_NOTES, StoryNotes
from dogear_worker.story_note_instructions import MAX_TOKENS as STORY_NOTE_TOKENS
from evals.cases import JudgePair
from evals.decision import ENOUGH, REPETITIONS_NEEDED, majority, taking_part
from evals.instructions import NOTES, KeyPoint, Notes, YesNo, notes_content, pair
from evals.memory_decision import MemoryStanding, decide_memory
from evals.memory_instructions import (
    FINDS,
    JUDGE_QUIZ,
    QUIZ,
    Quiz,
    Ratings,
    StoryCheck,
    check_instructions,
    for_book,
    quiz_content,
    with_earlier,
    written,
)
from evals.models import HAIKU, JUDGE, PRICES, SONNET, Request
from evals.run import JUDGE_TOKENS, MAX_TOKENS, REPETITIONS, mean
from evals.session import Row, Session, together
from evals.story_cases import Story, StoryFault, StoryKind, StorySummary

CHECKER = SONNET
BOOK_WORDS = 50_000
MILLION = 1_000_000
# The instructions ask for this many, and the tie-break compares counts.
QUESTIONS = 3


@dataclass(frozen=True)
class Memory:
    name: str
    form: Literal["none", "key points", "story notes", "text"]
    writer: str | None = None


NONE = Memory("none", "none")
MEMORIES = (
    NONE,
    Memory("key points, haiku", "key points", HAIKU),
    Memory("story notes, haiku", "story notes", HAIKU),
    Memory("story notes, sonnet", "story notes", SONNET),
    Memory("whole earlier text", "text"),
)

type Case = tuple[str, int]


@dataclass(frozen=True)
class MemoryScore:
    # None for a summary without a fault.
    found: bool | None
    accused: bool
    # What the check lists as missing; reported, not decided on.
    listed_as_missing: int


@dataclass(frozen=True)
class MemoryChecked:
    """One repetition of one case. No row where the memory of the check is missing."""

    case: Case
    kind: StoryKind
    row: Row | None
    score: MemoryScore | None


type MemoryRounds = list[list[MemoryChecked]]


@dataclass(frozen=True)
class Asked:
    """The questions that one memory gave for one story, and what the judge says of them."""

    quiz: Quiz
    ratings: Ratings

    def deep(self) -> int:
        return sum(one.supported and one.asks_for != "fact" for one in self.ratings.ratings)

    def supported(self) -> int:
        return sum(one.supported for one in self.ratings.ratings)


def scores_of(rounds: MemoryRounds) -> dict[Case, list[MemoryScore]]:
    held: dict[Case, list[MemoryScore]] = {}
    for checks in rounds:
        for checked in checks:
            scores = held.setdefault(checked.case, [])
            if checked.score:
                scores.append(checked.score)
    return held


def found_by_case(rounds: MemoryRounds) -> dict[Case, bool]:
    outcomes: dict[Case, bool] = {}
    for case, scores in scores_of(rounds).items():
        found = majority([one.found for one in scores if one.found is not None])
        if found is not None:
            outcomes[case] = found
    return outcomes


def accused_cases(rounds: MemoryRounds) -> set[Case]:
    """The cases without a fault that the check calls wrong."""
    return {
        case
        for case, scores in scores_of(rounds).items()
        if majority([one.accused for one in scores if one.found is None])
    }


def rows_of(rounds: MemoryRounds) -> list[Row]:
    return [one.row for checks in rounds for one in checks if one.row and one.score]


@dataclass(frozen=True)
class MemoryChoice:
    """What the decision rule chooses from."""

    standings: dict[str, MemoryStanding]
    # The memories with too few answers.
    left_out: list[str]
    cases: int

    def chosen(self) -> MemoryStanding | None:
        others = [held for name, held in self.standings.items() if name != NONE.name]
        return decide_memory(self.standings.get(NONE.name), others)


@dataclass
class MemoryResults:
    bound: float
    # The mean length of the earlier reading sessions of a story, in words.
    earlier_words: float
    judged: tuple[int, int] = (0, 0)
    unanswered: int = 0
    rejected: str = ""
    checks: dict[str, MemoryRounds] = field(default_factory=dict)
    notes: dict[str, dict[str, Row]] = field(default_factory=dict)
    # What each memory holds of each story, by reading session, in its first sample.
    held: dict[tuple[str, str], tuple[str, ...]] = field(default_factory=dict)
    # The questions of each memory for each story, where the judge gave a rating.
    asked: dict[tuple[str, str], Asked] = field(default_factory=dict)
    winner: str | None = None
    spent: float = 0.0
    stopped: bool = False
    failures: list[Row] = field(default_factory=list)

    def repetitions(self) -> int:
        return max((len(rounds) for rounds in self.checks.values()), default=0)

    def notes_cost(self, memory: Memory) -> float:
        """The mean cost of the notes of one reading session of a story."""
        rows = self.notes.get(memory.name, {}).values()
        return mean([row.cost for row in rows if row.status == "ok"])

    def check_cost(self, memory: Memory) -> float:
        return mean([row.cost for row in rows_of(self.checks.get(memory.name, []))])

    def book_cost(self, memory: Memory) -> float:
        """An estimate of notes and check for one reading session at the end of a long book.

        The memory grows with the text before it: the check reads all of it,
        and so does the writer of the notes.
        """
        tokens = [row.input_tokens for row in rows_of(self.checks.get(memory.name, []))]
        without = [row.input_tokens for row in rows_of(self.checks.get(NONE.name, []))]
        held = max(0.0, mean(tokens) - mean(without))
        added = held * (BOOK_WORDS / self.earlier_words - 1)
        price = PRICES[CHECKER][0] + (PRICES[memory.writer][0] if memory.writer else 0.0)
        return self.notes_cost(memory) + self.check_cost(memory) + added * price / MILLION

    def without_questions(self) -> dict[str, list[str]]:
        """The stories for which a memory has no usable questions with a rating."""
        stories = {case[0] for rounds in self.checks.values() for case in scores_of(rounds)}
        lacking = {
            name: sorted(story for story in stories if (name, story) not in self.asked)
            for name in self.checks
        }
        return {name: held for name, held in lacking.items() if held}

    def deep(self, names: Sequence[str]) -> dict[str, int]:
        """The supported questions beyond a fact, on the stories that each memory has them for."""
        stories = {story for _, story in self.asked}
        common = [story for story in stories if all((name, story) in self.asked for name in names)]
        return {name: sum(self.asked[name, story].deep() for story in common) for name in names}

    def standing(self, memory: Memory, deep: int, only: set[Case] | None = None) -> MemoryStanding:
        """What a memory did, on all cases or on those of `only`."""
        rounds = [
            [one for one in checks if only is None or one.case in only]
            for checks in self.checks[memory.name]
        ]
        found = found_by_case(rounds)
        return MemoryStanding(
            name=memory.name,
            found=sum(found.values()),
            faults=len(found),
            accused=len(accused_cases(rounds)),
            deep=deep,
            cost=self.book_cost(memory),
        )

    def standings(self) -> list[MemoryStanding]:
        shown = [memory for memory in MEMORIES if self.checks.get(memory.name)]
        deep = self.deep([memory.name for memory in shown])
        return [self.standing(memory, deep[memory.name]) for memory in shown]

    def choice(self) -> MemoryChoice:
        """The memories with enough answers, on the cases that all of them answered."""
        held = {name: scores_of(rounds) for name, rounds in self.checks.items() if rounds}
        answered = {
            name: {case for case, scores in cases.items() if len(scores) >= ENOUGH}
            for name, cases in held.items()
        }
        names, common = taking_part(answered, max(map(len, held.values()), default=0))
        deep = self.deep(names)
        standings = {
            memory.name: self.standing(memory, deep[memory.name], common)
            for memory in MEMORIES
            if memory.name in names
        }
        return MemoryChoice(standings, [name for name in held if name not in names], len(common))


class MemoryEvaluation:
    def __init__(
        self, session: Session, stories: Sequence[Story], memories: Sequence[Memory] = MEMORIES
    ) -> None:
        self.session: Session = session
        self.stories: Sequence[Story] = stories
        self.memories: Sequence[Memory] = memories
        self.results: MemoryResults = MemoryResults(
            bound=session.bound,
            earlier_words=mean(
                [sum(len(text.split()) for text in story.earlier) for story in stories]
            ),
        )

    async def finds(self, remark: str, fault: str) -> bool | None:
        request = Request(JUDGE, "low", FINDS, pair(remark, fault), YesNo, JUDGE_TOKENS)
        answer = (await self.session.ask("judge", request)).parsed(YesNo)
        return None if answer is None else answer.yes

    async def test_judge(self, pairs: Sequence[JudgePair]) -> bool:
        answers = await together([self.finds(one.a, one.b) for one in pairs])
        right = sum(answer is one.same for answer, one in zip(answers, pairs, strict=False))
        self.results.judged = (right, len(pairs))
        self.results.unanswered = sum(answer is None for answer in answers)
        return not self.session.stopped and 10 * right >= 9 * len(pairs)

    def note_request(
        self, memory: Memory, writer: str, story: Story, earlier: Sequence[Notes | StoryNotes]
    ) -> Request:
        passage = story.sessions[len(earlier)]
        if memory.form == "key points":
            before: tuple[KeyPoint, ...] = tuple(
                point for notes in earlier if isinstance(notes, Notes) for point in notes.key_points
            )
            content = notes_content(passage, Notes(key_points=before) if before else None)
            instructions = for_book(NOTES, story.language)
            return Request(writer, "medium", instructions, content, Notes, MAX_TOKENS)
        content = with_earlier([written(notes) for notes in earlier], ("passage", passage))
        instructions = for_book(STORY_NOTES, story.language)
        return Request(writer, EFFORT, instructions, content, StoryNotes, STORY_NOTE_TOKENS)

    async def memory(self, memory: Memory, story: Story, sample: int) -> tuple[str, ...] | None:
        """What is known of the earlier reading sessions, or None when a writer gave no answer."""
        if memory.form == "text":
            return story.earlier
        if memory.writer is None:
            return ()
        rows = self.results.notes.setdefault(memory.name, {})
        notes: list[Notes | StoryNotes] = []
        for _ in story.earlier:
            request = self.note_request(memory, memory.writer, story, notes)
            row = await self.session.ask(f"notes {memory.name}", request, sample)
            rows[row.key] = row
            answer = row.parsed(Notes if memory.form == "key points" else StoryNotes)
            if answer is None:
                return None
            notes.append(answer)
        return tuple(written(one) for one in notes)

    async def questions(self, memory: Memory, story: Story) -> None:
        earlier = await self.memory(memory, story, 1)
        if earlier is None:
            return
        self.results.held[memory.name, story.name] = earlier
        content = with_earlier(earlier, ("passage", story.last))
        instructions = for_book(QUIZ, story.language)
        request = Request(CHECKER, "medium", instructions, content, Quiz, MAX_TOKENS)
        quiz = (await self.session.ask(f"questions {memory.name}", request)).parsed(Quiz)
        if quiz is None or len(quiz.questions) != QUESTIONS:
            return
        # The judge reads the whole story, and nothing that names the memory.
        content = quiz_content(story.sessions, quiz)
        request = Request(JUDGE, "low", JUDGE_QUIZ, content, Ratings, JUDGE_TOKENS)
        ratings = (await self.session.ask("judge questions", request)).parsed(Ratings)
        if ratings is None:
            return
        numbers = [one.number for one in ratings.ratings]
        if numbers == list(range(1, QUESTIONS + 1)):
            self.results.asked[memory.name, story.name] = Asked(quiz, ratings)

    async def found(self, fault: StoryFault, remarks: Sequence[str]) -> bool | None:
        unsettled = False
        for remark in remarks:
            finds = await self.finds(remark, fault.description)
            if finds:
                return True
            unsettled = unsettled or finds is None
        return None if unsettled else False

    async def score(self, summary: StorySummary, answer: StoryCheck) -> MemoryScore | None:
        accused, listed = bool(answer.misunderstandings), len(answer.missing)
        if summary.fault is None:
            return MemoryScore(None, accused, listed)
        # The place in the summary is not enough: the remark has to know what is true.
        remarks = (
            [f"The summary leaves out: {one.what}" for one in answer.missing]
            if summary.kind == "missing"
            else [
                f"The summary is wrong here: '{one.summary_quote}'. {one.explanation}"
                for one in answer.misunderstandings
            ]
        )
        found = await self.found(summary.fault, remarks)
        return None if found is None else MemoryScore(found, accused, listed)

    async def check(
        self, memory: Memory, story: Story, number: int, repetition: int
    ) -> MemoryChecked:
        summary = story.summaries[number]
        case = (story.name, number)
        earlier = await self.memory(memory, story, repetition)
        if earlier is None:
            return MemoryChecked(case, summary.kind, None, None)
        request = Request(
            CHECKER,
            "medium",
            check_instructions(story.language, summary.language),
            with_earlier(earlier, ("passage", story.last), ("summary", summary.text)),
            StoryCheck,
            MAX_TOKENS,
        )
        row = await self.session.ask(f"check {memory.name}", request, repetition)
        answer = row.parsed(StoryCheck)
        score = await self.score(summary, answer) if answer else None
        return MemoryChecked(case, summary.kind, row, score)

    async def run_checks(self) -> None:
        self.results.checks = {memory.name: [] for memory in self.memories}
        for repetition in range(1, REPETITIONS + 1):
            done = await together(
                [
                    self.check(memory, story, number, repetition)
                    for memory in self.memories
                    for story in self.stories
                    for number in range(len(story.summaries))
                ]
            )
            if self.session.stopped:
                return
            size = len(done) // len(self.memories)
            for place, memory in enumerate(self.memories):
                self.results.checks[memory.name].append(done[place * size : (place + 1) * size])

    async def run(self, pairs: Sequence[JudgePair]) -> MemoryResults:
        if await self.test_judge(pairs):
            _ = await together(
                [
                    self.questions(memory, story)
                    for memory in self.memories
                    for story in self.stories
                ]
            )
            await self.run_checks()
            if self.results.repetitions() >= REPETITIONS_NEEDED:
                chosen = self.results.choice().chosen()
                self.results.winner = chosen.name if chosen else None
        self.results.spent = self.session.spent
        self.results.stopped = self.session.stopped
        self.results.rejected = self.session.rejected
        self.results.failures = self.session.failures()
        return self.results


async def evaluate_memory(
    session: Session,
    stories: Sequence[Story],
    pairs: Sequence[JudgePair],
    memories: Sequence[Memory] = MEMORIES,
) -> MemoryResults:
    return await MemoryEvaluation(session, stories, memories).run(pairs)
