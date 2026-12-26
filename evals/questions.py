"""The evaluation of the questions: its cases, its requests and a run.

A request to a model is the one of the assessment worker. The judge is tested
first. Then come the answers, and the judgement of each usable one.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, TypeAdapter

from dogear_derived.tiers import ages_of
from dogear_domain.accounts import TIERS, Tier
from dogear_domain.assessment import (
    BASIC_QUESTIONS,
    INFERENTIAL_QUESTIONS,
    OPTIONS,
    Question,
    QuestionDraft,
    quoted_question,
)
from dogear_domain.identifiers import QuestionId
from dogear_domain.reading import Words, quote_start, quoted_words
from dogear_worker.assessment import assessed_material, checked
from dogear_worker.check_format import Check
from dogear_worker.ports import CheckWritten
from dogear_worker.rubrics import DEFAULT_MODEL, EFFORT, MAX_TOKENS, instructions_for
from dogear_worker_contract.assessment import (
    AskedQuestion,
    AssessmentRequest,
    AssessmentResponse,
)
from dogear_worker_contract.story_notes import StoryNotes
from evals.cases import ROOT, Language, Record, Summary, Text, load_texts, read
from evals.models import JUDGE, Request
from evals.question_decision import (
    WHOLE_SET,
    Part,
    QuestionStanding,
    decides,
    failed_parts,
)
from evals.question_instructions import (
    JUDGE_QUESTIONS,
    LETTERS,
    Judged,
    Judgement,
    Kind,
    Letter,
    judge_content,
)
from evals.run import JUDGE_TOKENS
from evals.session import NO_ANSWER, Row, Session, together
from evals.story_cases import SESSIONS, Story, StorySummary, load_stories

NOTES_DIR = ROOT / "question-notes"
JUDGE_PAIRS = ROOT / "question-judge-pairs.json"
# The labels of the requests in the journal.
ANSWERS = "questions"
JUDGING = "judge questions"
# The order in which the judge reads the three basic and two inferential questions.
ORDER = (3, 0, 1, 4, 2)

type State = Literal["judged", "unjudged", "unusable", "unanswered"]


class PairQuestion(Record):
    question: str
    options: tuple[str, ...] = Field(min_length=OPTIONS, max_length=OPTIONS)
    kind: Kind
    right: tuple[Letter, ...]


class PairPassage(Record):
    passage: str
    questions: tuple[PairQuestion, ...]


def load_pairs(path: Path) -> tuple[PairPassage, ...]:
    return TypeAdapter(tuple[PairPassage, ...]).validate_json(read(path))


def load_notes(path: Path) -> tuple[StoryNotes, ...]:
    """The fixed notes of the reading sessions before the last one of a story."""
    earlier = SESSIONS - 1
    held = Annotated[tuple[StoryNotes, ...], Field(min_length=earlier, max_length=earlier)]
    return TypeAdapter(held).validate_json(read(path))


@dataclass(frozen=True)
class Case:
    """One request on the passage of a text or a story, for the ages of a tier."""

    name: str
    tier: Tier
    request: AssessmentRequest

    def content(self) -> str:
        return assessed_material(self.request)


def _request(
    language: Language,
    passage: str,
    earlier: Sequence[StoryNotes],
    summary: tuple[str | None, Language],
    tier: Tier,
) -> AssessmentRequest:
    text, own = summary
    youngest, oldest = ages_of(tier)
    return AssessmentRequest(
        language=language,
        passage=[passage],
        earlier=list(earlier),
        absent_before=False,
        summary=text,
        own_language=own,
        youngest=youngest,
        oldest=oldest,
        basic_questions=BASIC_QUESTIONS,
        inferential_questions=INFERENTIAL_QUESTIONS,
    )


def _summary(held: Text | Story, kind: Literal["complete", "mistake"]) -> tuple[str, Language]:
    """The first summary of a kind."""
    summaries: Sequence[Summary | StorySummary] = held.summaries
    one = next(one for one in summaries if one.kind == kind)
    return one.text, one.language


def _cases(held: Text | Story, passage: str, earlier: Sequence[StoryNotes]) -> list[Case]:
    """Without a summary, with the complete one, and with one that holds a mistake."""
    complete = _summary(held, "complete")
    # The request without a summary takes the language of the complete one.
    summaries: tuple[tuple[str | None, Language], ...] = (
        (None, complete[1]),
        complete,
        _summary(held, "mistake"),
    )
    return [
        Case(held.name, tier, _request(held.language, passage, earlier, summary, tier))
        for tier, summary in zip(TIERS, summaries, strict=True)
    ]


def _directories(root: Path) -> set[str]:
    return {path.name for path in root.iterdir() if path.is_dir()}


def load_cases(
    texts: Path, stories: Path, notes: Path, names: tuple[str, ...] = ()
) -> tuple[Case, ...]:
    """The cases of the named texts and stories, or of all of them."""
    text_names, story_names = _directories(texts), _directories(stories)
    unknown = set(names) - text_names - story_names
    if unknown:
        raise ValueError(f"no such text or story: {', '.join(sorted(unknown))}")
    named_texts = tuple(name for name in names if name in text_names)
    named_stories = tuple(name for name in names if name in story_names)
    cases: list[Case] = []
    # No name at all means every one, so a side that none of the names is on is not loaded.
    for text in load_texts(texts, named_texts) if named_texts or not names else ():
        cases += _cases(text, text.session_2, ())
    for story in load_stories(stories, named_stories) if named_stories or not names else ():
        cases += _cases(story, story.last, load_notes(notes / f"{story.name}.json"))
    return tuple(cases)


@dataclass(frozen=True)
class Shown:
    """A question as a reader is asked it, with the kind that it was written as."""

    kind: Kind
    question: Question


@dataclass(frozen=True)
class Outcome:
    case: Case
    state: State
    # The questions in the order of the judge, and what it said of each.
    questions: tuple[Shown, ...] = ()
    judged: tuple[Judged, ...] = ()
    # What a usable answer says about its summary.
    misunderstandings: int = 0
    unquoted: int = 0
    # Why an answer is not usable.
    reason: str = ""


@dataclass(frozen=True)
class Dispute:
    """A question that the judge does not see as the model wrote it."""

    case: Case
    shown: Shown
    judged: Judged

    @property
    def marked(self) -> Letter:
        return LETTERS[self.shown.question.right]


def only_marked(shown: Shown, judged: Judged) -> bool:
    return judged.right == (LETTERS[shown.question.right],)


@dataclass(frozen=True)
class JudgeCheck:
    """What the judge said of the questions of its own check."""

    total: int = 0
    right_options: int = 0
    right_kinds: int = 0
    # The passages without a judgement.
    unanswered: int = 0

    @property
    def passes(self) -> bool:
        """All options right, and the kind on all but one."""
        return (
            self.total > 0
            and self.right_options == self.total
            and self.right_kinds >= self.total - 1
        )


@dataclass
class Results:
    bound: float
    checked: JudgeCheck = field(default_factory=JudgeCheck)
    outcomes: list[Outcome] = field(default_factory=list)
    # The answered requests to the model of the worker.
    answers: list[Row] = field(default_factory=list)
    spent: float = 0.0
    stopped: bool = False
    # What the service said to a request that it rejected.
    rejected: str = ""
    failures: list[Row] = field(default_factory=list)

    def count(self, state: State) -> int:
        return sum(outcome.state == state for outcome in self.outcomes)

    def _pairs(self) -> list[tuple[Case, Shown, Judged]]:
        return [
            (outcome.case, shown, judged)
            for outcome in self.outcomes
            if outcome.state == "judged"
            for shown, judged in zip(outcome.questions, outcome.judged, strict=True)
        ]

    def standing(self) -> QuestionStanding:
        pairs = self._pairs()
        of_kind = {
            kind: [judged.kind for _, shown, judged in pairs if shown.kind == kind]
            for kind in ("basic", "inferential")
        }
        usable = self.count("judged")
        answers = usable + self.count("unusable")
        return QuestionStanding(
            basic=len(of_kind["basic"]),
            judged_basic=of_kind["basic"].count("basic"),
            inferential=len(of_kind["inferential"]),
            judged_inferential=of_kind["inferential"].count("inferential"),
            questions=len(pairs),
            one_right=sum(only_marked(shown, judged) for _, shown, judged in pairs),
            answers=answers,
            usable=usable,
            lacking=WHOLE_SET - answers,
        )

    def decision(self) -> tuple[Part, ...] | None:
        """The parts of the rule that fail, or None where nothing is decided."""
        standing = self.standing()
        complete = self.checked.passes and not self.stopped and not self.rejected
        return failed_parts(standing) if complete and decides(standing) else None

    def disputes(self) -> list[Dispute]:
        return [
            Dispute(case, shown, judged)
            for case, shown, judged in self._pairs()
            if judged.kind != shown.kind or not only_marked(shown, judged)
        ]


def asking(case: Case) -> Request:
    """The request of the assessment worker, at its first attempt."""
    return Request(
        DEFAULT_MODEL,
        EFFORT,
        instructions_for(case.request),
        case.content(),
        Check,
        MAX_TOKENS,
    )


def judging(passage: str, questions: Sequence[tuple[str, Sequence[str]]]) -> Request:
    content = judge_content(passage, questions)
    return Request(JUDGE, "low", JUDGE_QUESTIONS, content, Judgement, JUDGE_TOKENS)


def _shown(response: AssessmentResponse, words: Words) -> tuple[Shown, ...] | None:
    """The questions as the core server would ask them, or None where one cannot be asked."""
    written: list[tuple[Kind, AskedQuestion]] = [
        *(("basic", one) for one in response.basic_questions),
        *(("inferential", one) for one in response.inferential_questions),
    ]
    held: list[Shown] = []
    for place, index in enumerate(ORDER):
        kind, one = written[index]
        draft = QuestionDraft(one.question, one.options, one.answer, one.passage_quote)
        # The ID turns the options, as for a reader, so the marked one keeps no place.
        question = quoted_question(
            QuestionId(UUID(int=place)), draft, quote_start(draft.quote, [words])
        )
        if question is None:
            return None
        held.append(Shown(kind, question))
    return tuple(held)


def outcome_of(case: Case, row: Row) -> Outcome:
    if row.status in NO_ANSWER or row.status == "other_model":
        return Outcome(case, "unanswered")
    answer = row.parsed(Check)
    if answer is None:
        return Outcome(case, "unusable", reason=row.status)
    response = checked(case.request, CheckWritten(answer, row.served_model))
    if not isinstance(response, AssessmentResponse):
        return Outcome(case, "unusable", reason="; ".join(response.rules))
    words: Words = [(word, None) for word in quoted_words(case.request.passage[0])]
    findings = [*response.misunderstandings, *response.missing]
    found = Outcome(
        case,
        "unjudged",
        misunderstandings=len(response.misunderstandings),
        unquoted=sum(not quote_start(one.passage_quote, [words])[0] for one in findings),
    )
    shown = _shown(response, words)
    if shown is None:
        return replace(found, state="unusable", reason="a question that cannot be asked")
    return replace(found, questions=shown)


class QuestionEvaluation:
    def __init__(self, session: Session, cases: Sequence[Case]) -> None:
        self.session: Session = session
        self.cases: Sequence[Case] = cases
        self.results: Results = Results(bound=session.bound)

    async def judgement(
        self, label: str, request: Request, number: int
    ) -> tuple[Judged, ...] | None:
        """The judgement of each of `number` questions, or None without one for each."""
        answer = (await self.session.ask(label, request)).parsed(Judgement)
        if answer is None:
            return None
        numbers = [one.number for one in answer.questions]
        return answer.questions if numbers == list(range(1, number + 1)) else None

    async def checked_passage(
        self, held: PairPassage
    ) -> tuple[PairPassage, tuple[Judged, ...] | None]:
        request = judging(held.passage, [(one.question, one.options) for one in held.questions])
        return held, await self.judgement("judge check", request, len(held.questions))

    async def test_judge(self, pairs: Sequence[PairPassage]) -> bool:
        done = await together([self.checked_passage(held) for held in pairs])
        answered = [
            (question, judged)
            for held, judgement in done
            if judgement
            for question, judged in zip(held.questions, judgement, strict=True)
        ]
        self.results.checked = JudgeCheck(
            total=sum(len(held.questions) for held in pairs),
            right_options=sum(
                sorted(judged.right) == sorted(question.right) for question, judged in answered
            ),
            right_kinds=sum(judged.kind == question.kind for question, judged in answered),
            unanswered=len(pairs) - sum(judgement is not None for _, judgement in done),
        )
        return not self.session.stopped and self.results.checked.passes

    async def answer(self, place: int, case: Case) -> tuple[int, Row]:
        return place, await self.session.ask(ANSWERS, asking(case))

    async def judge(self, place: int, outcome: Outcome) -> tuple[int, Outcome]:
        questions = [(one.question.text, one.question.options) for one in outcome.questions]
        request = judging(outcome.case.request.passage[0], questions)
        judged = await self.judgement(JUDGING, request, len(questions))
        if judged is None:
            return place, outcome
        return place, replace(outcome, state="judged", judged=judged)

    async def run(self, pairs: Sequence[PairPassage]) -> Results:
        if await self.test_judge(pairs):
            rows = sorted(
                await together([self.answer(place, case) for place, case in enumerate(self.cases)]),
                key=lambda held: held[0],
            )
            outcomes = {place: outcome_of(self.cases[place], row) for place, row in rows}
            judged = await together(
                [
                    self.judge(place, outcome)
                    for place, outcome in outcomes.items()
                    if outcome.state == "unjudged"
                ]
            )
            outcomes.update(judged)
            self.results.outcomes = list(outcomes.values())
            self.results.answers = [row for _, row in rows if row.status not in NO_ANSWER]
        self.results.spent = self.session.spent
        self.results.stopped = self.session.stopped
        self.results.rejected = self.session.rejected
        self.results.failures = self.session.failures()
        return self.results


async def evaluate_questions(
    session: Session, cases: Sequence[Case], pairs: Sequence[PairPassage]
) -> Results:
    return await QuestionEvaluation(session, cases).run(pairs)
