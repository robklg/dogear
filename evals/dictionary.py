"""The evaluation of the dictionary: its cases, its lookup, its requests and a run.

The words of the cases are looked up once, into a file that stays outside git,
because the text of an entry is under CC BY-SA. A request to a model is the one of
the assessment worker for a reading session with unknown words, `with` the
entries of that file and `without` them. The judge is tested first. Then come the
answers, and the judgement of each one that has a usable entry.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime
from pathlib import Path
from typing import Literal
from uuid import UUID

from pydantic import Field, TypeAdapter

from dogear_application.ports import Dictionary
from dogear_derived.tiers import ages_of
from dogear_domain.accounts import Tier
from dogear_domain.assessment import (
    BASIC_QUESTIONS,
    QuestionDraft,
    general_question,
    quoted_question,
)
from dogear_domain.identifiers import QuestionId
from dogear_domain.language import Language as LanguageCode
from dogear_domain.reading import Words, holds, quote_start, quoted_words, word_key
from dogear_domain.rejection import Rejected
from dogear_domain.words import looked_up_as
from dogear_worker import rubrics
from dogear_worker.assessment import assessed_material, checked
from dogear_worker.check_format import CheckWithGeneralWords, format_of
from dogear_worker.ports import CheckWritten
from dogear_worker_contract.assessment import (
    AssessmentRequest,
    AssessmentResponse,
    DictionaryEntry,
    ExplainedWord,
    GeneralWord,
)
from evals.cases import ROOT, Language, Record, read
from evals.dictionary_decision import (
    ANSWERS_OF_A_VARIANT,
    Help,
    Part,
    Standing,
    Tally,
    decides,
    failed_alone,
    failed_parts,
    help_of,
    measures,
)
from evals.dictionary_instructions import JUDGE, JUDGE_TOKENS, Explained, judge_content
from evals.models import JUDGE as JUDGE_MODEL
from evals.models import Request
from evals.session import NO_ANSWER, Row, Session, together
from evals.word_instructions import JudgedWord, WordJudgement

CASES_FILE = ROOT / "dictionary-cases.json"
PAIRS_FILE = ROOT / "dictionary-judge-pairs.json"
REPETITIONS = 3
# The labels of the requests in the journal.
ANSWERS = "dictionary"
JUDGING = "judge dictionary"
CHECKING = "judge check"

type Kind = Literal["rare", "several", "ordinary", "general"]
# The kinds that the dictionary is to help with.
HARD: frozenset[Kind] = frozenset({"rare", "general"})
type Variant = Literal["with", "without"]
VARIANTS: tuple[Variant, ...] = ("without", "with")
# `counted`: its entries go into the figures.
type State = Literal["counted", "unjudged", "unanswered"]
# The text of each word that the dictionary holds, by its language and the word.
type Entries = Mapping[tuple[Language, str], str]


class WordKey(Record):
    word: str
    kind: Kind
    # What the word means: in its sentence, or usually where it is a general one.
    meaning: str
    # The base form of a word that stands in its passage as an inflected form.
    form_of: str | None = None


class DictionaryCase(Record):
    """One invented passage with its unknown words, for the ages of a tier."""

    name: str
    language: Language
    own_language: Language
    tier: Tier
    passage: str
    words: tuple[WordKey, ...]

    def request(self, entries: Entries | None) -> AssessmentRequest:
        """The request of the core server, with these entries of a dictionary or none."""
        youngest, oldest = ages_of(self.tier)
        words = [held.word for held in self.words if held.kind != "general"]
        general = [held.word for held in self.words if held.kind == "general"]
        found = [
            DictionaryEntry(word=word, text=text)
            for word in (*words, *general)
            if (text := (entries or {}).get((self.language, word))) is not None
        ]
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
            words=words,
            general_words=general,
            dictionary=found,
        )


class Pair(Record):
    """An explanation with the answers that the judge is to give of it."""

    passage: str
    word: str
    meaning: str
    depends_on: tuple[str, ...] = ()
    general: bool = False
    explanation: str = Field(min_length=1)
    fits: bool
    # Null for a general word, of which the check counts `fits` alone.
    names: bool = False
    adds: bool = False


class _WordPair(Record):
    """A pair of `word-judge-pairs.json`."""

    passage: str
    word: str
    here: str
    depends_on: tuple[str, ...]
    explanation: str
    fits: bool
    names: bool
    adds: bool


class _GeneralPair(Record):
    passage: str
    word: str
    meaning: str
    explanation: str
    fits: bool


class LookedUpWord(Record):
    language: Language
    word: str
    # None where the dictionary does not hold the word.
    text: str | None
    sources: tuple[str, ...]


class EntriesFile(Record):
    """What the dictionary said of the words of the cases, and when."""

    dictionary: str
    looked_up_at: datetime
    words: tuple[LookedUpWord, ...]

    def entries(self) -> Entries:
        return {(one.language, one.word): one.text for one in self.words if one.text is not None}

    def is_of(self, cases: Sequence[DictionaryCase]) -> bool:
        """Whether the words were looked up that these cases name."""
        looked_up = {(one.language, one.word) for one in self.words}
        return looked_up == {(case.language, held.word) for case in cases for held in case.words}


def load_cases(path: Path, names: tuple[str, ...] = ()) -> tuple[DictionaryCase, ...]:
    """The named cases, or all of them."""
    cases = TypeAdapter(tuple[DictionaryCase, ...]).validate_json(read(path))
    unknown = set(names) - {case.name for case in cases}
    if unknown:
        raise ValueError(f"no such passage: {', '.join(sorted(unknown))}")
    return tuple(case for case in cases if not names or case.name in names)


def load_pairs(words: Path, general: Path) -> tuple[Pair, ...]:
    """The pairs of the set `words`, and after them those on general words."""
    of_words = TypeAdapter(tuple[_WordPair, ...]).validate_json(read(words))
    of_general = TypeAdapter(tuple[_GeneralPair, ...]).validate_json(read(general))
    return (
        *(
            Pair(
                passage=one.passage,
                word=one.word,
                meaning=one.here,
                depends_on=one.depends_on,
                explanation=one.explanation,
                fits=one.fits,
                names=one.names,
                adds=one.adds,
            )
            for one in of_words
        ),
        *(
            Pair(
                passage=one.passage,
                word=one.word,
                meaning=one.meaning,
                general=True,
                explanation=one.explanation,
                fits=one.fits,
            )
            for one in of_general
        ),
    )


async def lookup(
    cases: Sequence[DictionaryCase], dictionary: Dictionary, now: datetime
) -> EntriesFile | Rejected[Literal["dictionary_unavailable"]]:
    """Look up the words of the cases, with one call for each language."""
    found: list[LookedUpWord] = []
    languages: list[Language] = [case.language for case in cases]
    for language in sorted(set(languages), key=languages.index):
        words = [held.word for case in cases if case.language == language for held in case.words]
        # As the core server asks for them.
        asked = {word: form for word in words if (form := looked_up_as(word)) is not None}
        said = await dictionary.look_up(LanguageCode(language), list(dict.fromkeys(asked.values())))
        if isinstance(said, Rejected):
            return said
        for word in words:
            entry = said.get(asked[word]) if word in asked else None
            found.append(
                LookedUpWord(
                    language=language,
                    word=word,
                    text=None if entry is None else entry.text,
                    sources=() if entry is None else entry.sources,
                )
            )
    return EntriesFile(dictionary=dictionary.name, looked_up_at=now, words=tuple(found))


def asking(case: DictionaryCase, variant: Variant, entries: Entries) -> Request:
    """The request of the assessment worker, at its first attempt, in one variant."""
    request = case.request(entries if variant == "with" else None)
    return Request(
        rubrics.DEFAULT_MODEL,
        rubrics.EFFORT,
        rubrics.instructions_for(request),
        assessed_material(request),
        format_of(request),
        rubrics.MAX_TOKENS,
    )


def judging(passage: str, words: Sequence[Explained]) -> Request:
    content = judge_content(passage, words)
    return Request(JUDGE_MODEL, "low", JUDGE, content, WordJudgement, JUDGE_TOKENS)


@dataclass(frozen=True)
class Entry:
    """One word of one answer."""

    key: WordKey
    # None where the answer has no usable entry for the word.
    explanation: str | None = None
    judged: JudgedWord | None = None

    @property
    def fits(self) -> bool:
        return self.judged is not None and self.judged.fits

    @property
    def adds(self) -> bool:
        return self.judged is not None and self.judged.adds


@dataclass(frozen=True)
class Answer:
    case: DictionaryCase
    variant: Variant
    repetition: int
    state: State
    entries: tuple[Entry, ...] = ()


def _stored_word(held: ExplainedWord, parts: Sequence[Words]) -> bool:
    """Whether the core server would store this entry of a word of the passage."""
    draft = QuestionDraft(held.question, held.options, held.answer, held.passage_quote)
    question = quoted_question(
        QuestionId(UUID(int=0)), draft, quote_start(held.passage_quote, parts)
    )
    return (
        question is not None
        and bool(held.explanation.strip())
        and holds(held.passage_quote, held.word)
    )


def _stored_general(held: GeneralWord) -> bool:
    """Whether the core server would store this entry of a general word."""
    draft = QuestionDraft(held.question, held.options, held.answer, "")
    question = general_question(QuestionId(UUID(int=0)), draft)
    return question is not None and bool(held.explanation.strip())


def answer_of(
    case: DictionaryCase, variant: Variant, repetition: int, row: Row, request: AssessmentRequest
) -> Answer:
    """What the core server would store of an answer. Where it gets none, no entry is usable."""
    if row.status in NO_ANSWER or row.status == "other_model":
        return Answer(case, variant, repetition, "unanswered")
    written = row.parsed(CheckWithGeneralWords)
    response = (
        None if written is None else checked(request, CheckWritten(written, row.served_model))
    )
    parts: list[Words] = [[(word, None) for word in quoted_words(case.passage)]]
    usable: dict[str, str] = {}
    if isinstance(response, AssessmentResponse):
        # The first entry of a word counts, as for the core server.
        of_passage = {word_key(one.word): one for one in reversed(response.words)}
        general = {word_key(one.word): one for one in reversed(response.general_words)}
        for key in case.words:
            name = word_key(key.word)
            if key.kind == "general":
                held = general.get(name)
                if held and _stored_general(held):
                    usable[key.word] = held.explanation.strip()
            elif (word := of_passage.get(name)) and _stored_word(word, parts):
                usable[key.word] = word.explanation.strip()
    entries = tuple(Entry(key, usable.get(key.word)) for key in case.words)
    asks = any(entry.explanation for entry in entries)
    return Answer(case, variant, repetition, "unjudged" if asks else "counted", entries)


@dataclass(frozen=True)
class JudgeCheck:
    """What the judge said of the explanations of its own check."""

    total: int = 0
    right_fits: int = 0
    # The pairs of which `names` and `adds` are counted: those of words of a passage.
    of_passage: int = 0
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
            and self.right_names >= self.of_passage - 1
            and self.right_adds >= self.of_passage - 1
        )


@dataclass
class DictionaryResults:
    bound: float
    # Why the run asks `without` alone, or empty where it asks both variants.
    not_measured: str = ""
    checked: JudgeCheck = field(default_factory=JudgeCheck)
    answers: list[Answer] = field(default_factory=list)
    # The words of the cases without an entry, as their case and the word.
    without_entry: tuple[tuple[str, str], ...] = ()
    # The answered requests to the model of the worker, with their variant.
    rows: list[tuple[Variant, Row]] = field(default_factory=list)
    spent: float = 0.0
    stopped: bool = False
    # What the service said to a request that it rejected.
    rejected: str = ""
    failures: list[Row] = field(default_factory=list)

    @property
    def variants(self) -> tuple[Variant, ...]:
        return ("without",) if self.not_measured else VARIANTS

    def count(self, state: State) -> int:
        return sum(answer.state == state for answer in self.answers)

    def whole_set(self) -> int:
        return ANSWERS_OF_A_VARIANT * len(self.variants)

    def lacking(self) -> int:
        """The requests of the set without an answer or a judgement."""
        return self.whole_set() - self.count("counted")

    def counted(self, variant: Variant) -> list[Answer]:
        return [one for one in self.answers if one.variant == variant and one.state == "counted"]

    def standing(self, variant: Variant) -> Standing:
        entries = [entry for answer in self.counted(variant) for entry in answer.entries]

        def of(kind: Kind) -> list[Entry]:
            return [one for one in entries if one.key.kind == kind]

        def fits(kind: Kind) -> int:
            return sum(one.fits for one in of(kind))

        passage = [one for one in entries if one.key.kind != "general"]
        return Standing(
            rare=len(of("rare")),
            rare_fits=fits("rare"),
            several=len(of("several")),
            several_fits=fits("several"),
            ordinary=len(of("ordinary")),
            ordinary_fits=fits("ordinary"),
            general=len(of("general")),
            general_fits=fits("general"),
            passage=len(passage),
            passage_adds=sum(one.adds for one in passage),
            entries=len(entries),
            usable=sum(one.explanation is not None for one in entries),
        )

    def decision(self) -> tuple[Part, ...] | None:
        """The parts of the rule that fail, or None where nothing is decided."""
        alone = bool(self.not_measured)
        complete = self.checked.passes and not self.stopped and not self.rejected
        if not (complete and decides(self.lacking(), alone=alone)):
            return None
        if alone:
            return failed_alone(self.standing("without"))
        return failed_parts(self.standing("with"), self.standing("without"))

    def tallies(self) -> dict[tuple[str, str], Tally]:
        """Each rare and general word that the dictionary holds, over its repetitions."""
        wrong: dict[tuple[str, str], int] = {}
        right: dict[tuple[str, str], int] = {}
        absent = set(self.without_entry)
        for answer in self.answers:
            if answer.state != "counted":
                continue
            for entry in answer.entries:
                word = (answer.case.name, entry.key.word)
                if entry.key.kind not in HARD or word in absent:
                    continue
                _ = wrong.setdefault(word, 0), right.setdefault(word, 0)
                if answer.variant == "with":
                    right[word] += entry.fits
                else:
                    wrong[word] += not entry.fits
        return {word: Tally(wrong[word], right[word]) for word in wrong}

    def help(self) -> Help | None:
        """What help the dictionary gives, or None where that is not measured or decided."""
        if self.not_measured or self.decision() is None:
            return None
        return help_of(tuple(self.tallies().values()))

    def disputes(self) -> list[tuple[Answer, Entry, JudgedWord]]:
        """The explanations that the judge did not take as the key asks."""
        return [
            (answer, entry, judged)
            for answer in self.answers
            if answer.state == "counted"
            for entry in answer.entries
            if (judged := entry.judged)
            and (not judged.fits or (judged.adds and entry.key.kind != "general"))
        ]


def _measured(cases: Sequence[DictionaryCase], entries: Entries | None) -> str:
    """Why the dictionary cannot be measured with these entries, or empty."""
    if entries is None:
        return "there is no file of entries"
    words = [
        (case.language, held.word) for case in cases for held in case.words if held.kind in HARD
    ]
    held = sum(word in entries for word in words)
    if measures(held, len(words)):
        return ""
    said = f"{held} of the {len(words)} rare and general words"
    return f"the file of entries holds an entry for {said}"


class DictionaryEvaluation:
    def __init__(
        self, session: Session, cases: Sequence[DictionaryCase], entries: Entries | None
    ) -> None:
        self.session: Session = session
        self.cases: Sequence[DictionaryCase] = cases
        self.entries: Entries = entries or {}
        absent = tuple(
            (case.name, held.word)
            for case in cases
            for held in case.words
            if (case.language, held.word) not in self.entries
        )
        self.results: DictionaryResults = DictionaryResults(
            bound=session.bound,
            not_measured=_measured(cases, entries),
            without_entry=() if entries is None else absent,
        )

    async def judgement(
        self, label: str, request: Request, number: int
    ) -> tuple[JudgedWord, ...] | None:
        """The judgement of each of `number` words, or None without one for each."""
        answer = (await self.session.ask(label, request)).parsed(WordJudgement)
        if answer is None:
            return None
        numbers = [one.number for one in answer.words]
        return answer.words if numbers == list(range(1, number + 1)) else None

    async def checked_pair(self, pair: Pair) -> tuple[Pair, JudgedWord | None]:
        word = Explained(pair.word, pair.meaning, pair.explanation, pair.depends_on, pair.general)
        judged = await self.judgement(CHECKING, judging(pair.passage, [word]), 1)
        return pair, judged[0] if judged else None

    async def test_judge(self, pairs: Sequence[Pair]) -> bool:
        done = await together([self.checked_pair(pair) for pair in pairs])
        answered = [(pair, judged) for pair, judged in done if judged]
        of_passage = [(pair, judged) for pair, judged in answered if not pair.general]
        self.results.checked = JudgeCheck(
            total=len(pairs),
            right_fits=sum(judged.fits == pair.fits for pair, judged in answered),
            of_passage=sum(not pair.general for pair in pairs),
            right_names=sum(judged.names == pair.names for pair, judged in of_passage),
            right_adds=sum(judged.adds == pair.adds for pair, judged in of_passage),
            unanswered=len(pairs) - len(answered),
        )
        return not self.session.stopped and self.results.checked.passes

    async def answer(
        self, place: int, case: DictionaryCase, variant: Variant, repetition: int
    ) -> tuple[int, Variant, Row, Answer]:
        request = case.request(self.entries if variant == "with" else None)
        row = await self.session.ask(ANSWERS, asking(case, variant, self.entries), repetition)
        return place, variant, row, answer_of(case, variant, repetition, row, request)

    async def judge(self, place: int, answer: Answer) -> tuple[int, Answer]:
        words = [
            Explained(
                entry.key.word,
                entry.key.meaning,
                entry.explanation,
                general=entry.key.kind == "general",
            )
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

    async def run(self, pairs: Sequence[Pair]) -> DictionaryResults:
        if await self.test_judge(pairs):
            # Passage by passage, so that a run that stops at its bound compares equals.
            asked: list[tuple[DictionaryCase, Variant, int]] = [
                (case, variant, repetition)
                for repetition in range(1, REPETITIONS + 1)
                for case in self.cases
                for variant in self.results.variants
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


async def evaluate_dictionary(
    session: Session,
    cases: Sequence[DictionaryCase],
    entries: Entries | None,
    pairs: Sequence[Pair],
) -> DictionaryResults:
    """A run on the cases, with what the dictionary said of their words, or None."""
    return await DictionaryEvaluation(session, cases, entries).run(pairs)
