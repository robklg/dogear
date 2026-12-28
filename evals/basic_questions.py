"""The evaluation of basic questions: its cases, its requests and a run.

A request for questions is the one of the assessment worker, in two wordings.
The model that answers them is checked first. Then come the answers, and for
each usable one its questions are answered from the gist and without a text.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Literal
from uuid import UUID

from pydantic import Field

from dogear_derived.tiers import ages_of
from dogear_domain.accounts import Tier
from dogear_domain.assessment import BASIC_QUESTIONS, OPTIONS, QuestionDraft, quoted_question
from dogear_domain.identifiers import QuestionId
from dogear_domain.reading import Words, quote_start, quoted_words
from dogear_worker import rubrics
from dogear_worker.assessment import assessed_material, checked
from dogear_worker.check_format import Check
from dogear_worker.ports import CheckWritten
from dogear_worker.story_note_instructions import language_name
from dogear_worker_contract.assessment import AssessmentRequest, AssessmentResponse
from evals.basic_question_decision import (
    WHOLE_SET,
    BasicStanding,
    Part,
    check_passes,
    decides,
    failed_parts,
)
from evals.basic_question_instructions import (
    FROM_GIST,
    WITHOUT_A_TEXT,
    Choice,
    FromGist,
    Guesses,
    gist_content,
    numbered,
)
from evals.basic_question_variants import PRESENT_BASIC, PRESENT_QUESTIONS
from evals.cases import ROOT, Language, Record, read
from evals.models import SONNET, Request
from evals.question_instructions import LETTERS, Letter
from evals.session import NO_ANSWER, Row, Session, together

PASSAGES = ROOT / "passages"
CHECK_FILE = ROOT / "basic-question-check.json"
REPETITIONS = 3
ANSWER_TOKENS = 4000
# The labels of the requests in the journal.
ANSWERS = "basic answers"
GIST = "from the gist"
GUESS = "without a text"

type Wording = Literal["present", "worker"]
WORDINGS: tuple[Wording, ...] = ("present", "worker")
type TextKind = Literal["tells", "informs", "argues"]
TEXT_KINDS: tuple[TextKind, ...] = ("tells", "informs", "argues")
type Half = Literal["first", "second"]
# `unrated`: one of the two requests about its questions has no usable reply.
type State = Literal["rated", "unrated", "unusable", "unanswered"]


class CaseFile(Record):
    language: Language
    tier: Tier
    text: TextKind
    # What a reader who followed the passage tells from memory: the key of the case.
    gist: str
    # Of one half of the passage.
    summary: str
    summary_tells: Half


class Passage(CaseFile):
    """One invented passage, as `evals/passages/<name>/` holds it."""

    name: str
    half_1: str
    half_2: str

    @property
    def whole(self) -> str:
        return f"{self.half_1}\n\n{self.half_2}"

    def request(self, *, summarised: bool) -> AssessmentRequest:
        youngest, oldest = ages_of(self.tier)
        return AssessmentRequest(
            language=self.language,
            passage=[self.whole],
            earlier=[],
            absent_before=False,
            summary=self.summary if summarised else None,
            own_language=self.language,
            youngest=youngest,
            oldest=oldest,
            basic_questions=BASIC_QUESTIONS,
            inferential_questions=0,
        )


def load_passages(root: Path, names: tuple[str, ...] = ()) -> tuple[Passage, ...]:
    """The named passages, or all of them, in the order of their names."""
    found = sorted(path.name for path in root.iterdir() if path.is_dir())
    unknown = set(names) - set(found)
    if unknown:
        raise ValueError(f"no such passage: {', '.join(sorted(unknown))}; there are: {found}")
    held: list[Passage] = []
    for name in found:
        if names and name not in names:
            continue
        case = CaseFile.model_validate_json(read(root / name / "case.json"))
        halves = {
            "name": name,
            "half_1": read(root / name / "half-1.txt"),
            "half_2": read(root / name / "half-2.txt"),
        }
        held.append(Passage.model_validate(case.model_dump() | halves))
    return tuple(held)


class KeyedQuestion(Record):
    """A question of the check whose gist settles it, or not."""

    question: str
    options: tuple[str, ...] = Field(min_length=OPTIONS, max_length=OPTIONS)
    answer: Choice


class CheckGist(Record):
    language: Language
    gist: str
    questions: tuple[KeyedQuestion, ...]


class GivenAway(Record):
    """A question of the check whose wrong options give themselves away by their form."""

    question: str
    options: tuple[str, ...] = Field(min_length=OPTIONS, max_length=OPTIONS)
    answer: Letter


class CheckGuess(Record):
    language: Language
    questions: tuple[GivenAway, ...]


class CheckFile(Record):
    gists: tuple[CheckGist, ...]
    without_a_text: tuple[CheckGuess, ...]


def load_check(path: Path) -> CheckFile:
    return CheckFile.model_validate_json(read(path))


def asking(case: Passage, wording: Wording, *, summarised: bool) -> Request:
    """The request of the assessment worker, at its first attempt, in one wording."""
    request = case.request(summarised=summarised)
    instructions = rubrics.instructions_for(request)
    if wording == "present":

        def filled(text: str) -> str:
            return text.format(
                book=language_name(request.language),
                own=language_name(request.own_language),
                ages=rubrics.ages_of(request.youngest, request.oldest),
                basic=request.basic_questions,
                inferential=request.inferential_questions,
            )

        for own, present in (
            (rubrics.BASIC, PRESENT_BASIC),
            (rubrics.QUESTIONS, PRESENT_QUESTIONS),
        ):
            instructions = instructions.replace(filled(own), filled(present))
    return Request(
        rubrics.DEFAULT_MODEL,
        rubrics.EFFORT,
        instructions,
        assessed_material(request),
        Check,
        rubrics.MAX_TOKENS,
    )


def rating(instructions: str, content: str, answer: type[FromGist | Guesses]) -> Request:
    return Request(SONNET, "low", instructions, content, answer, ANSWER_TOKENS)


def half_of(case: Passage, quote: str) -> Half:
    """The half of the passage in which a quote starts."""
    words: Words = [(word, place) for place, word in enumerate(quoted_words(case.whole))]
    _, start = quote_start(quote, [words])
    return "first" if start is not None and start < len(quoted_words(case.half_1)) else "second"


@dataclass(frozen=True)
class Asked:
    """A question as a reader is asked it, and how it was answered."""

    text: str
    options: tuple[str, ...]
    right: int
    quote: str
    half: Half
    from_gist: Choice | None = None
    without_a_text: Choice | None = None

    @property
    def marked(self) -> Letter:
        return LETTERS[self.right]

    @property
    def followed(self) -> bool:
        return self.from_gist == self.marked

    @property
    def guessed(self) -> bool:
        return self.without_a_text == self.marked

    @property
    def longest(self) -> bool:
        """Whether the right option is longer than each of the others."""
        length = len(self.options[self.right])
        others = (one for place, one in enumerate(self.options) if place != self.right)
        return all(len(one) < length for one in others)


@dataclass(frozen=True)
class Answer:
    case: Passage
    wording: Wording
    summarised: bool
    repetition: int
    state: State
    questions: tuple[Asked, ...] = ()
    # Why an answer is not usable.
    reason: str = ""


def answer_of(
    case: Passage, wording: Wording, repetition: int, row: Row, *, summarised: bool
) -> Answer:
    """The questions as the core server would ask them, or why there are none."""
    held = Answer(case, wording, summarised, repetition, "unrated")
    if row.status in NO_ANSWER or row.status == "other_model":
        return replace(held, state="unanswered")
    written = row.parsed(Check)
    if written is None:
        return replace(held, state="unusable", reason=row.status)
    response = checked(case.request(summarised=summarised), CheckWritten(written, row.served_model))
    if not isinstance(response, AssessmentResponse):
        return replace(held, state="unusable", reason="; ".join(response.rules))
    words: Words = [(word, None) for word in quoted_words(case.whole)]
    questions: list[Asked] = []
    for place, one in enumerate(response.basic_questions):
        draft = QuestionDraft(one.question, one.options, one.answer, one.passage_quote)
        # The ID turns the options, as for a reader, so the marked one keeps no place.
        question = quoted_question(
            QuestionId(UUID(int=place)), draft, quote_start(draft.quote, [words])
        )
        if question is None:
            return replace(held, state="unusable", reason="a question that cannot be asked")
        questions.append(
            Asked(
                question.text,
                tuple(question.options),
                question.right,
                question.quote,
                half_of(case, question.quote),
            )
        )
    return replace(held, questions=tuple(questions))


@dataclass(frozen=True)
class CheckResult:
    """What the answering model said of the questions of its own check."""

    settled: int = 0
    right_settled: int = 0
    guesses: int = 0
    right_guesses: int = 0
    # The requests of the check without a usable reply.
    unanswered: int = 0

    @property
    def passes(self) -> bool:
        return check_passes(self.right_settled, self.right_guesses)


@dataclass
class BasicResults:
    bound: float
    check: CheckResult = field(default_factory=CheckResult)
    answers: list[Answer] = field(default_factory=list)
    # The answered requests for questions, with their wording.
    rows: list[tuple[Wording, Row]] = field(default_factory=list)
    spent: float = 0.0
    stopped: bool = False
    # What the service said to a request that it rejected.
    rejected: str = ""
    failures: list[Row] = field(default_factory=list)

    def of(self, wording: Wording, state: State) -> list[Answer]:
        return [one for one in self.answers if one.wording == wording and one.state == state]

    def count(self, state: State, wording: Wording) -> int:
        return len(self.of(wording, state))

    def lacking(self, wording: Wording) -> int:
        """The answers of a wording that have no reply or are not rated."""
        return WHOLE_SET - self.count("rated", wording) - self.count("unusable", wording)

    def questions(self, wording: Wording) -> list[tuple[Answer, Asked]]:
        return [(answer, one) for answer in self.of(wording, "rated") for one in answer.questions]

    def standing(self, wording: Wording) -> BasicStanding:
        held = self.questions(wording)
        without_story = [one for answer, one in held if answer.case.text != "tells"]
        rated = self.count("rated", wording)
        return BasicStanding(
            questions=len(held),
            followed=sum(one.followed for _, one in held),
            without_story_questions=len(without_story),
            followed_without_story=sum(one.followed for one in without_story),
            guessed=sum(one.guessed for _, one in held),
            answers=rated + self.count("unusable", wording),
            usable=rated,
        )

    def told(self, wording: Wording, *, summarised: bool) -> tuple[int, int]:
        """The questions whose quote stands in the half that the summary tells, and all."""
        held = [
            one.half == answer.case.summary_tells
            for answer, one in self.questions(wording)
            if answer.summarised == summarised
        ]
        return sum(held), len(held)

    @property
    def complete(self) -> bool:
        return (
            self.check.passes
            and not self.stopped
            and not self.rejected
            and all(decides(self.lacking(wording)) for wording in WORDINGS)
        )

    def decision(self) -> tuple[Part, ...] | None:
        """The parts of the rule that fail, or None where nothing is decided."""
        if not self.complete:
            return None
        return failed_parts(self.standing("worker"), self.standing("present"))


class BasicEvaluation:
    def __init__(self, session: Session, cases: Sequence[Passage], check: CheckFile) -> None:
        self.session: Session = session
        self.cases: Sequence[Passage] = cases
        self.check: CheckFile = check
        self.results: BasicResults = BasicResults(bound=session.bound)

    async def choices(self, label: str, request: Request, number: int) -> tuple[Choice, ...] | None:
        """The option for each of `number` questions, or None without one for each.

        A broken reply is asked for once more, because a run that continues
        would read the same one from the journal.
        """
        for repetition in (1, 2):
            row = await self.session.ask(label, request, repetition)
            if row.status in NO_ANSWER:
                return None
            if row.status != "ok":
                continue
            answer = (
                FromGist.model_validate_json(row.text).questions
                if request.answer is FromGist
                else Guesses.model_validate_json(row.text).questions
            )
            if [one.number for one in answer] == list(range(1, number + 1)):
                return tuple(one.option for one in answer)
        return None

    async def checked_gist(self, held: CheckGist) -> tuple[bool, int, int]:
        """Whether there is a reply, and the questions that are answered as the key says."""
        questions = [(one.question, one.options) for one in held.questions]
        request = rating(FROM_GIST, gist_content(held.gist, questions), FromGist)
        said = await self.choices(f"check {GIST}", request, len(questions))
        if said is None:
            return False, 0, 0
        return True, sum(a == b.answer for a, b in zip(said, held.questions, strict=True)), 0

    async def checked_guess(self, held: CheckGuess) -> tuple[bool, int, int]:
        questions = [(one.question, one.options) for one in held.questions]
        request = rating(WITHOUT_A_TEXT, numbered(questions), Guesses)
        said = await self.choices(f"check {GUESS}", request, len(questions))
        if said is None:
            return False, 0, 0
        return True, 0, sum(a == b.answer for a, b in zip(said, held.questions, strict=True))

    async def test_answering(self) -> bool:
        done = await together(
            [
                *(self.checked_gist(held) for held in self.check.gists),
                *(self.checked_guess(held) for held in self.check.without_a_text),
            ]
        )
        requests = len(self.check.gists) + len(self.check.without_a_text)
        self.results.check = CheckResult(
            settled=sum(len(held.questions) for held in self.check.gists),
            right_settled=sum(settled for _, settled, _ in done),
            guesses=sum(len(held.questions) for held in self.check.without_a_text),
            right_guesses=sum(guesses for _, _, guesses in done),
            unanswered=requests - sum(replied for replied, _, _ in done),
        )
        return not self.session.stopped and self.results.check.passes

    async def answer(
        self, place: int, case: Passage, wording: Wording, repetition: int, *, summarised: bool
    ) -> tuple[int, Wording, Row, Answer]:
        request = asking(case, wording, summarised=summarised)
        row = await self.session.ask(ANSWERS, request, repetition)
        answer = answer_of(case, wording, repetition, row, summarised=summarised)
        return place, wording, row, answer

    async def rate(self, place: int, answer: Answer) -> tuple[int, Answer]:
        questions = [(one.text, one.options) for one in answer.questions]
        number = len(questions)
        content = gist_content(answer.case.gist, questions)
        from_gist = await self.choices(GIST, rating(FROM_GIST, content, FromGist), number)
        request = rating(WITHOUT_A_TEXT, numbered(questions), Guesses)
        guesses = await self.choices(GUESS, request, number)
        if from_gist is None or guesses is None:
            return place, answer
        rated = tuple(
            replace(one, from_gist=said, without_a_text=guess)
            for one, said, guess in zip(answer.questions, from_gist, guesses, strict=True)
        )
        return place, replace(answer, state="rated", questions=rated)

    async def run(self) -> BasicResults:
        if await self.test_answering():
            # Passage by passage, so that a run that stops at its bound compares equals.
            asked: list[tuple[Passage, Wording, bool, int]] = [
                (case, wording, summarised, repetition)
                for repetition in range(1, REPETITIONS + 1)
                for case in self.cases
                for summarised in (False, True)
                for wording in WORDINGS
            ]
            requests = [
                self.answer(place, case, wording, repetition, summarised=summarised)
                for place, (case, wording, summarised, repetition) in enumerate(asked)
            ]
            done = sorted(await together(requests), key=lambda held: held[0])
            answers = {place: answer for place, _, _, answer in done}
            answers.update(
                await together(
                    [
                        self.rate(place, answer)
                        for place, answer in answers.items()
                        if answer.state == "unrated"
                    ]
                )
            )
            self.results.answers = list(answers.values())
            self.results.rows = [
                (wording, row) for _, wording, row, _ in done if row.status not in NO_ANSWER
            ]
        self.results.spent = self.session.spent
        self.results.stopped = self.session.stopped
        self.results.rejected = self.session.rejected
        self.results.failures = self.session.failures()
        return self.results


async def evaluate_basic_questions(
    session: Session, cases: Sequence[Passage], check: CheckFile
) -> BasicResults:
    return await BasicEvaluation(session, cases, check).run()
