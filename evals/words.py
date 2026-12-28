"""The evaluation of explanations of unknown words: its cases, its requests and a run.

A request to a model is the one of the assessment worker for a reading session
with unknown words, in two variants. The judge is tested first. Then come the
answers, and the judgement of each one that has a usable entry.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Literal
from uuid import UUID

from pydantic import Field, TypeAdapter

from dogear_derived.tiers import ages_of
from dogear_domain.accounts import Tier
from dogear_domain.assessment import BASIC_QUESTIONS, QuestionDraft, quoted_question
from dogear_domain.identifiers import QuestionId
from dogear_domain.reading import Words, holds, quote_start, quoted_words, word_key
from dogear_worker import rubrics
from dogear_worker.assessment import assessed_material, checked
from dogear_worker.check_format import CheckWithWords
from dogear_worker.ports import CheckWritten
from dogear_worker.story_note_instructions import language_name
from dogear_worker_contract.assessment import (
    AssessmentRequest,
    AssessmentResponse,
    ExplainedWord,
)
from evals.cases import ROOT, Language, Record, read
from evals.models import JUDGE, Request
from evals.run import JUDGE_TOKENS
from evals.session import NO_ANSWER, Row, Session, together
from evals.word_decision import (
    WHOLE_SET,
    Part,
    WordStanding,
    decides,
    failed_parts,
)
from evals.word_instructions import JUDGE_WORDS, JudgedWord, WordJudgement, judge_content
from evals.word_variants import PRESENT_WORDS

CASES_FILE = ROOT / "word-cases.json"
PAIRS_FILE = ROOT / "word-judge-pairs.json"
REPETITIONS = 3
# The labels of the requests in the journal.
ANSWERS = "words"
JUDGING = "judge words"
CHECKING = "judge check"

type Variant = Literal["present", "worker"]
VARIANTS: tuple[Variant, ...] = ("present", "worker")
# `counted`: its entries go into the figures.
type State = Literal["counted", "unjudged", "unanswered"]


class WordKey(Record):
    word: str
    # What the word means in its sentence.
    here: str
    # The other words of the sentence that the meaning depends on.
    depends_on: tuple[str, ...]


class WordCase(Record):
    """One invented passage with its unknown words, for the ages of a tier."""

    name: str
    language: Language
    own_language: Language
    tier: Tier
    passage: str
    words: tuple[WordKey, ...]

    def request(self) -> AssessmentRequest:
        youngest, oldest = ages_of(self.tier)
        return AssessmentRequest(
            language=self.language,
            passage=[self.passage],
            earlier=[],
            absent_before=False,
            summary=None,
            own_language=self.own_language,
            youngest=youngest,
            oldest=oldest,
            basic_questions=BASIC_QUESTIONS,
            inferential_questions=0,
            words=[held.word for held in self.words],
        )


class WordPair(Record):
    """An explanation with the answers that the judge is to give of it."""

    passage: str
    word: str
    here: str
    depends_on: tuple[str, ...]
    explanation: str = Field(min_length=1)
    fits: bool
    names: bool
    adds: bool


def load_cases(path: Path, names: tuple[str, ...] = ()) -> tuple[WordCase, ...]:
    """The named cases, or all of them."""
    cases = TypeAdapter(tuple[WordCase, ...]).validate_json(read(path))
    unknown = set(names) - {case.name for case in cases}
    if unknown:
        raise ValueError(f"no such passage: {', '.join(sorted(unknown))}")
    return tuple(case for case in cases if not names or case.name in names)


def load_pairs(path: Path) -> tuple[WordPair, ...]:
    return TypeAdapter(tuple[WordPair, ...]).validate_json(read(path))


def asking(case: WordCase, variant: Variant) -> Request:
    """The request of the assessment worker, at its first attempt, in one variant."""
    request = case.request()
    instructions = rubrics.instructions_for(request)
    if variant == "present":

        def filled(words: str) -> str:
            return words.format(
                book=language_name(request.language),
                own=language_name(request.own_language),
                ages=rubrics.ages_of(request.youngest, request.oldest),
                basic=request.basic_questions,
                inferential=request.inferential_questions,
            )

        instructions = instructions.replace(filled(rubrics.WORDS), filled(PRESENT_WORDS))
    return Request(
        rubrics.DEFAULT_MODEL,
        rubrics.EFFORT,
        instructions,
        assessed_material(request),
        CheckWithWords,
        rubrics.MAX_TOKENS,
    )


def judging(passage: str, words: Sequence[tuple[str, str, Sequence[str], str]]) -> Request:
    content = judge_content(passage, words)
    return Request(JUDGE, "low", JUDGE_WORDS, content, WordJudgement, JUDGE_TOKENS)


@dataclass(frozen=True)
class Entry:
    """One word of one answer."""

    key: WordKey
    # None where the answer has no usable entry for the word.
    explanation: str | None = None
    judged: JudgedWord | None = None


@dataclass(frozen=True)
class Answer:
    case: WordCase
    variant: Variant
    repetition: int
    state: State
    entries: tuple[Entry, ...] = ()


def _stored(held: ExplainedWord, word: str, parts: Sequence[Words]) -> bool:
    """Whether the core server would store this entry of the word."""
    draft = QuestionDraft(held.question, held.options, held.answer, held.passage_quote)
    question = quoted_question(
        QuestionId(UUID(int=0)), draft, quote_start(held.passage_quote, parts)
    )
    return (
        question is not None and bool(held.explanation.strip()) and holds(held.passage_quote, word)
    )


def answer_of(case: WordCase, variant: Variant, repetition: int, row: Row) -> Answer:
    """What the core server would store of an answer. Where it gets none, no entry is usable."""
    if row.status in NO_ANSWER or row.status == "other_model":
        return Answer(case, variant, repetition, "unanswered")
    written = row.parsed(CheckWithWords)
    response = (
        None
        if written is None
        else checked(case.request(), CheckWritten(written, row.served_model))
    )
    usable: dict[str, ExplainedWord] = {}
    if isinstance(response, AssessmentResponse):
        # The first entry of a word counts, as for the core server.
        usable = {word_key(one.word): one for one in reversed(response.words)}
    parts: list[Words] = [[(word, None) for word in quoted_words(case.passage)]]
    entries = tuple(
        Entry(key, held.explanation.strip())
        if (held := usable.get(word_key(key.word))) and _stored(held, key.word, parts)
        else Entry(key)
        for key in case.words
    )
    asks = any(entry.explanation for entry in entries)
    return Answer(case, variant, repetition, "unjudged" if asks else "counted", entries)


@dataclass(frozen=True)
class JudgeCheck:
    """What the judge said of the explanations of its own check."""

    total: int = 0
    right_fits: int = 0
    right_names: int = 0
    right_adds: int = 0
    # The explanations without a judgement.
    unanswered: int = 0

    @property
    def passes(self) -> bool:
        """Every `fits` right, and at most one miss in each of the others."""
        return (
            self.total > 0
            and self.right_fits == self.total
            and self.right_names >= self.total - 1
            and self.right_adds >= self.total - 1
        )


@dataclass
class WordResults:
    bound: float
    checked: JudgeCheck = field(default_factory=JudgeCheck)
    answers: list[Answer] = field(default_factory=list)
    # The answered requests to the model of the worker, with their variant.
    rows: list[tuple[Variant, Row]] = field(default_factory=list)
    spent: float = 0.0
    stopped: bool = False
    # What the service said to a request that it rejected.
    rejected: str = ""
    failures: list[Row] = field(default_factory=list)

    def count(self, state: State) -> int:
        return sum(answer.state == state for answer in self.answers)

    def lacking(self) -> int:
        """The requests of the set without an answer or a judgement."""
        return WHOLE_SET - self.count("counted")

    def _entries(self, variant: Variant) -> list[Entry]:
        return [
            entry
            for answer in self.answers
            if answer.variant == variant and answer.state == "counted"
            for entry in answer.entries
        ]

    def standing(self, variant: Variant) -> WordStanding:
        entries = self._entries(variant)
        doing = [one for one in entries if one.key.depends_on]
        ordinary = [one for one in entries if not one.key.depends_on]
        return WordStanding(
            doing=len(doing),
            doing_held=sum(
                bool(one.judged and one.judged.fits and one.judged.names) for one in doing
            ),
            ordinary=len(ordinary),
            ordinary_fits=sum(bool(one.judged and one.judged.fits) for one in ordinary),
            ordinary_adds=sum(bool(one.judged and one.judged.adds) for one in ordinary),
            entries=len(entries),
            usable=sum(one.explanation is not None for one in entries),
        )

    def decision(self) -> tuple[Part, ...] | None:
        """The parts of the rule that fail, or None where nothing is decided."""
        complete = self.checked.passes and not self.stopped and not self.rejected
        if not (complete and decides(self.lacking())):
            return None
        return failed_parts(self.standing("worker"), self.standing("present"))

    def disputes(self) -> list[tuple[Answer, Entry, JudgedWord]]:
        """The explanations that the judge did not take as the key asks."""
        return [
            (answer, entry, judged)
            for answer in self.answers
            if answer.state == "counted"
            for entry in answer.entries
            if (judged := entry.judged)
            and (not judged.fits or judged.adds or (entry.key.depends_on and not judged.names))
        ]


class WordEvaluation:
    def __init__(self, session: Session, cases: Sequence[WordCase]) -> None:
        self.session: Session = session
        self.cases: Sequence[WordCase] = cases
        self.results: WordResults = WordResults(bound=session.bound)

    async def judgement(
        self, label: str, request: Request, number: int
    ) -> tuple[JudgedWord, ...] | None:
        """The judgement of each of `number` words, or None without one for each."""
        answer = (await self.session.ask(label, request)).parsed(WordJudgement)
        if answer is None:
            return None
        numbers = [one.number for one in answer.words]
        return answer.words if numbers == list(range(1, number + 1)) else None

    async def checked_pair(self, pair: WordPair) -> tuple[WordPair, JudgedWord | None]:
        words = [(pair.word, pair.here, pair.depends_on, pair.explanation)]
        judged = await self.judgement(CHECKING, judging(pair.passage, words), 1)
        return pair, judged[0] if judged else None

    async def test_judge(self, pairs: Sequence[WordPair]) -> bool:
        done = await together([self.checked_pair(pair) for pair in pairs])
        answered = [(pair, judged) for pair, judged in done if judged]
        self.results.checked = JudgeCheck(
            total=len(pairs),
            right_fits=sum(judged.fits == pair.fits for pair, judged in answered),
            right_names=sum(judged.names == pair.names for pair, judged in answered),
            right_adds=sum(judged.adds == pair.adds for pair, judged in answered),
            unanswered=len(pairs) - len(answered),
        )
        return not self.session.stopped and self.results.checked.passes

    async def answer(
        self, place: int, case: WordCase, variant: Variant, repetition: int
    ) -> tuple[int, Variant, Row, Answer]:
        row = await self.session.ask(ANSWERS, asking(case, variant), repetition)
        return place, variant, row, answer_of(case, variant, repetition, row)

    async def judge(self, place: int, answer: Answer) -> tuple[int, Answer]:
        words = [
            (entry.key.word, entry.key.here, entry.key.depends_on, entry.explanation)
            for entry in answer.entries
            if entry.explanation
        ]
        request = judging(answer.case.passage, words)
        judged = await self.judgement(JUDGING, request, len(words))
        if judged is None:
            return place, answer
        left = iter(judged)
        entries = tuple(
            replace(entry, judged=next(left)) if entry.explanation else entry
            for entry in answer.entries
        )
        return place, replace(answer, state="counted", entries=entries)

    async def run(self, pairs: Sequence[WordPair]) -> WordResults:
        if await self.test_judge(pairs):
            # Passage by passage, so that a run that stops at its bound compares equals.
            asked: list[tuple[WordCase, Variant, int]] = [
                (case, variant, repetition)
                for repetition in range(1, REPETITIONS + 1)
                for case in self.cases
                for variant in VARIANTS
            ]
            done = sorted(
                await together([self.answer(place, *one) for place, one in enumerate(asked)]),
                key=lambda held: held[0],
            )
            answers = {place: answer for place, _, _, answer in done}
            answers.update(
                await together(
                    [
                        self.judge(place, answer)
                        for place, answer in answers.items()
                        if answer.state == "unjudged"
                    ]
                )
            )
            self.results.answers = list(answers.values())
            self.results.rows = [
                (variant, row) for _, variant, row, _ in done if row.status not in NO_ANSWER
            ]
        self.results.spent = self.session.spent
        self.results.stopped = self.session.stopped
        self.results.rejected = self.session.rejected
        self.results.failures = self.session.failures()
        return self.results


async def evaluate_words(
    session: Session, cases: Sequence[WordCase], pairs: Sequence[WordPair]
) -> WordResults:
    return await WordEvaluation(session, cases).run(pairs)
