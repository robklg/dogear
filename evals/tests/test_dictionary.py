"""The evaluation of the dictionary: its cases, its requests, its rule, its lookup and a run."""

import json
import re
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path
from typing import override

import httpx
import pytest

from dogear_domain.reading import word_key
from dogear_domain.words import looked_up_as
from dogear_worker import rubrics
from dogear_worker.assessment import assess
from dogear_worker.check_format import (
    CheckWithGeneralWords,
    ExplainedWord,
    GeneralWord,
    Question,
)
from dogear_worker.ports import LlmProvider, ProviderUnavailable
from dogear_worker_contract.assessment import AssessmentRequest
from evals.__main__ import Places, main
from evals.cases import Language
from evals.dictionary import (
    CASES_FILE,
    PAIRS_FILE,
    DictionaryCase,
    DictionaryResults,
    Entries,
    EntriesFile,
    asking,
    evaluate_dictionary,
    load_cases,
    load_pairs,
)
from evals.dictionary_decision import (
    Standing,
    Tally,
    decides,
    failed_alone,
    failed_parts,
    help_of,
    measures,
)
from evals.dictionary_report import render_dictionary
from evals.models import JUDGE, Reply, Request
from evals.session import Session
from evals.word_instructions import JudgedWord, WordJudgement
from evals.words import PAIRS_FILE as WORD_PAIRS

CASES = load_cases(CASES_FILE)
PAIRS = load_pairs(WORD_PAIRS, PAIRS_FILE)
KINDS = {"rare": 2, "several": 1, "ordinary": 1, "general": 1}
ALL_WORDS: list[tuple[Language, str]] = [
    (case.language, held.word) for case in CASES for held in case.words
]
ENTRIES: Entries = {key: f"# invented meaning of {key[1]}" for key in ALL_WORDS}
HARD = [
    (case.language, held.word)
    for case in CASES
    for held in case.words
    if held.kind in {"rare", "general"}
]
# What the stand-in says of a word that it explains wrongly.
WRONG = "Something else: "


def entries_for(hard: int) -> Entries:
    """Entries for every other word, and for this many of the rare and general ones."""
    left = set(HARD[hard:])
    return {key: text for key, text in ENTRIES.items() if key not in left}


def tag(content: str, name: str) -> str:
    found = re.search(rf"<{name}>\n(.*?)\n</{name}>", content, re.DOTALL)
    assert found is not None
    return found[1]


def case_of(content: str) -> DictionaryCase:
    passage = tag(content, "passage")
    (case,) = [one for one in CASES if one.passage == passage]
    return case


def sentences(passage: str) -> list[str]:
    return re.split(r"(?:(?<=[.!?])|(?<=[.!?]\"))\s+(?=\"?[A-Z])", passage)


def sentence_of(passage: str, word: str) -> str:
    (found,) = [one for one in sentences(passage) if f" {word_key(word)} " in f" {word_key(one)} "]
    return found


@dataclass(frozen=True)
class Said:
    """A word that the stand-in is to explain, and whether the request held entries."""

    case: DictionaryCase
    word: str
    helped: bool


# Whether the stand-in explains a word wrongly.
type Wrong = Callable[[Said], bool]


def never(_: Said) -> bool:
    return False


def written(request: Request, wrong: Wrong = never) -> CheckWithGeneralWords:
    """A usable answer to the request of a case."""
    case = case_of(request.content)
    helped = "<dictionary>" in request.content

    def said(word: str) -> str:
        mark = WRONG if wrong(Said(case, word, helped)) else ""
        return f"{mark}What {word} of {case.name} means."

    words = tuple(
        ExplainedWord(
            word=held.word,
            explanation=said(held.word),
            question=f"What does {held.word} mean?",
            options=("one", "two", "three"),
            answer=0,
            passage_quote=sentence_of(case.passage, held.word),
        )
        for held in case.words
        if held.kind != "general"
    )
    general = tuple(
        GeneralWord(
            word=held.word,
            explanation=said(held.word),
            question=f"What does {held.word} mean?",
            options=("one", "two", "three"),
            answer=0,
        )
        for held in case.words
        if held.kind == "general"
    )
    basic = tuple(
        Question(
            question=f"Who did it {number}?",
            options=("yes", "no", "maybe"),
            answer=0,
            passage_quote=sentences(case.passage)[0],
        )
        for number in range(3)
    )
    return CheckWithGeneralWords(
        misunderstandings=(),
        missing=(),
        basic_questions=basic,
        inferential_questions=(),
        words=words,
        general_words=general,
    )


def asked(content: str) -> list[dict[str, str]]:
    """The fields of each word that the judge is asked about."""
    blocks = re.split(r"\n\n(?=\d+\.\n)", tag(content, "words"))
    return [
        dict(line.split(": ", 1) for line in block.split("\n") if ": " in line) for block in blocks
    ]


def judged(request: Request) -> WordJudgement:
    """Right on every pair of the check; a word of a case fits unless it was explained wrongly."""
    known = {one.explanation: one for one in PAIRS}
    held: list[JudgedWord] = []
    for number, fields in enumerate(asked(request.content), start=1):
        pair = known.get(fields["explanation"])
        if pair:
            fits, names, adds = pair.fits, pair.names, pair.adds
        else:
            fits, names, adds = not fields["explanation"].startswith(WRONG), False, False
        held.append(JudgedWord(number=number, fits=fits, names=names, adds=adds))
    return WordJudgement(words=tuple(held))


def ok(request: Request, text: str) -> Reply:
    return Reply("ok", text, request.model, "end_turn", 1000, 500)


type Change = Callable[[Request], Reply | None]


class Scripted:
    def __init__(self, change: Change = lambda _: None, wrong: Wrong = never) -> None:
        self.requests: list[Request] = []
        self.change: Change = change
        self.wrong: Wrong = wrong

    async def ask(self, request: Request) -> Reply:
        self.requests.append(request)
        changed = self.change(request)
        if changed:
            return changed
        if request.answer is CheckWithGeneralWords:
            return ok(request, written(request, self.wrong).model_dump_json())
        return ok(request, judged(request).model_dump_json())

    def answers(self) -> list[Request]:
        return [one for one in self.requests if one.model != JUDGE]


def of_check(request: Request) -> bool:
    return request.answer is WordJudgement and any(
        one.explanation in request.content for one in PAIRS
    )


async def run(
    tmp_path: Path,
    *,
    entries: Entries | None = ENTRIES,
    change: Change = lambda _: None,
    wrong: Wrong = never,
    bound: float = 100,
) -> DictionaryResults:
    session = Session(Scripted(change, wrong), tmp_path, bound)
    return await evaluate_dictionary(session, CASES, entries, PAIRS)


# The cases.


def test_there_are_six_passages_in_two_languages_for_the_three_tiers() -> None:
    assert len(CASES) == 6
    assert Counter(case.language for case in CASES) == {"nl": 3, "en": 3}
    assert Counter(case.tier for case in CASES) == {"starter": 2, "explorer": 2, "navigator": 2}
    assert [case.language for case in CASES if case.own_language != case.language] == ["en"]
    assert {case.own_language for case in CASES} == {"nl", "en"}
    for case in CASES:
        assert 120 <= len(case.passage.split()) <= 180
        assert Counter(held.kind for held in case.words) == KINDS


def test_each_word_stands_once_in_its_passage_and_each_general_word_does_not() -> None:
    for case in CASES:
        for held in case.words:
            found = f" {word_key(case.passage)} ".count(f" {word_key(held.word)} ")
            assert found == (0 if held.kind == "general" else 1), held.word
            assert held.meaning.strip()


def test_a_rare_word_of_each_passage_is_an_inflected_form() -> None:
    for case in CASES:
        forms = [held for held in case.words if held.kind == "rare" and held.form_of is not None]
        assert forms, case.name
        assert all(held.form_of != held.word for held in forms)


def test_each_word_can_be_looked_up() -> None:
    for _, word in ALL_WORDS:
        assert looked_up_as(word) == word
        assert not re.search(r"\d", word)
        assert len(word.split()) <= 4
    assert len(set(ALL_WORDS)) == len(ALL_WORDS)


def test_the_check_of_the_judge_has_four_general_explanations_more() -> None:
    general = PAIRS[8:]

    assert len(PAIRS) == 12
    assert len({one.explanation for one in PAIRS}) == 12
    assert [one.general for one in PAIRS] == [False] * 8 + [True] * 4
    assert Counter(one.fits for one in general) == {True: 2, False: 2}
    for one in general:
        assert f" {word_key(one.word)} " not in f" {word_key(one.passage)} "


# The requests.


class Recorder(LlmProvider):
    """A provider of the worker that keeps what it is asked, and answers nothing."""

    def __init__(self) -> None:
        self.asked: list[tuple[str, str]] = []

    @override
    async def check(
        self, request: AssessmentRequest, instructions: str, material: str
    ) -> ProviderUnavailable:
        self.asked.append((instructions, material))
        return ProviderUnavailable()


async def test_each_variant_asks_as_the_worker_does() -> None:
    for case in CASES:
        for entries in (None, ENTRIES):
            request = case.request(entries)
            provider = Recorder()

            _ = await assess(provider, request)

            measured = asking(case, "without" if entries is None else "with", ENTRIES)
            assert provider.asked == [(measured.instructions, measured.content)]
            assert (measured.model, measured.effort, measured.max_tokens, measured.answer) == (
                rubrics.DEFAULT_MODEL,
                rubrics.EFFORT,
                rubrics.MAX_TOKENS,
                CheckWithGeneralWords,
            )
            assert (request.basic_questions, request.inferential_questions) == (3, 0)
            assert request.summary is None
            passage_words = [held.word for held in case.words if held.kind != "general"]
            assert request.words == passage_words
            assert request.general_words == [
                held.word for held in case.words if held.kind == "general"
            ]
            sent = [] if entries is None else [held.word for held in case.words]
            assert sorted(one.word for one in request.dictionary) == sorted(sent)


def test_the_two_variants_differ_in_the_entries_and_their_instructions_alone(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(rubrics, "DICTIONARY", "Read the entries. ")
    monkeypatch.setattr(rubrics, "DICTIONARY_GENERAL", "Take the usual one. ")
    for case in CASES:
        helped, alone = asking(case, "with", ENTRIES), asking(case, "without", ENTRIES)

        assert helped.instructions.count("Read the entries. ") == 1
        assert helped.instructions.count("Take the usual one. ") == 1
        without_them = helped.instructions.replace("Read the entries. ", "")
        assert without_them.replace("Take the usual one. ", "") == alone.instructions
        block = f"\n\n<dictionary>\n{tag(helped.content, 'dictionary')}\n</dictionary>"
        assert helped.content.replace(block, "") == alone.content
        assert replace(helped, instructions=alone.instructions, content=alone.content) == alone


async def test_each_variant_is_asked_three_times_of_each_passage(tmp_path: Path) -> None:
    model = Scripted()

    results = await evaluate_dictionary(Session(model, tmp_path, 100), CASES, ENTRIES, PAIRS)

    helped = ["<dictionary>" in one.content for one in model.answers()]
    assert Counter(helped) == {True: 18, False: 18}
    for variant in ("with", "without"):
        assert results.standing(variant) == GOOD
    assert results.lacking() == 0
    assert results.decision() == ()
    assert results.help() == "not shown"


# The judge.


async def test_the_judge_gets_the_passage_the_word_and_the_key_and_no_variant_or_entry(
    tmp_path: Path,
) -> None:
    model = Scripted()

    _ = await evaluate_dictionary(Session(model, tmp_path, 100), CASES, ENTRIES, PAIRS)

    judging = [one for one in model.requests if one.model == JUDGE]
    of_cases = [one for one in judging if not of_check(one)]
    assert len(judging) - len(of_cases) == len(PAIRS)
    assert of_cases
    for request in judging:
        assert re.findall(r"<(\w+)>", request.content) == ["passage", "words"]
        said = f"{request.instructions}\n{request.content}"
        assert "invented meaning" not in said
        assert "<dictionary>" not in said
        for fields in asked(request.content):
            assert set(fields) <= {"word", "key", "depends on", "general", "explanation"}
    for request in of_cases:
        (case,) = [one for one in CASES if one.passage == tag(request.content, "passage")]
        assert [
            (fields["word"], fields["key"], fields.get("general"))
            for fields in asked(request.content)
        ] == [
            (held.word, held.meaning, "yes" if held.kind == "general" else None)
            for held in case.words
        ]


def judge_wrong(part: str, places: tuple[int, ...]) -> Change:
    """A judge that says the opposite of one part on some pairs of its check."""
    wrong = [PAIRS[place].explanation for place in places]

    def changed(request: Request) -> Reply | None:
        if not of_check(request) or not any(text in request.content for text in wrong):
            return None
        held = judged(request).words[0].model_dump()
        held[part] = not held[part]
        return ok(request, json.dumps({"words": [held]}))

    return changed


@pytest.mark.requirement("EVAL-003")
@pytest.mark.parametrize(
    ("part", "places", "passing"),
    [
        ("fits", (0,), False),
        ("fits", (11,), False),
        ("names", (0,), True),
        ("names", (0, 1), False),
        ("names", (8, 9), True),
        ("adds", (0,), True),
        ("adds", (0, 1), False),
        ("adds", (8, 9), True),
    ],
)
async def test_a_judge_that_fails_its_check_decides_nothing(
    tmp_path: Path, part: str, places: tuple[int, ...], *, passing: bool
) -> None:
    model = Scripted(judge_wrong(part, places))

    results = await evaluate_dictionary(Session(model, tmp_path, 100), CASES, ENTRIES, PAIRS)

    assert results.checked.passes is passing
    assert (results.decision() is not None) is passing
    if not passing:
        assert len(model.requests) == len(PAIRS)
        report = render_dictionary(results)
        assert "Nothing is decided" in report
        assert "The judge did not pass its check." in report


# The rule.

GOOD = Standing(
    rare=36,
    rare_fits=36,
    several=18,
    several_fits=18,
    ordinary=18,
    ordinary_fits=18,
    general=18,
    general_fits=18,
    passage=72,
    passage_adds=0,
    entries=90,
    usable=90,
)


def both(**held: int) -> tuple[Standing, Standing]:
    return replace(GOOD, **held), replace(GOOD, **held)


@pytest.mark.requirement("EVAL-003")
@pytest.mark.parametrize(
    ("helped", "alone", "expected"),
    [
        (GOOD, GOOD, ()),
        (*both(rare_fits=31), ()),
        (*both(rare_fits=30), ("rare",)),
        (replace(GOOD, rare_fits=34), GOOD, ()),
        (replace(GOOD, rare_fits=33), GOOD, ("rare",)),
        (replace(GOOD, several_fits=17), GOOD, ()),
        (replace(GOOD, several_fits=16), GOOD, ("several",)),
        (*both(ordinary_fits=17), ()),
        (*both(ordinary_fits=16), ("ordinary",)),
        (replace(GOOD, ordinary_fits=17), GOOD, ()),
        (replace(GOOD, ordinary_fits=16), GOOD, ("ordinary",)),
        (replace(GOOD, general_fits=17), GOOD, ()),
        (replace(GOOD, general_fits=16), GOOD, ("general with entries",)),
        (replace(GOOD, passage_adds=4), GOOD, ()),
        (replace(GOOD, passage_adds=5), GOOD, ("adds",)),
        (replace(GOOD, usable=86), GOOD, ()),
        (replace(GOOD, usable=85), GOOD, ("usable",)),
        (*both(general_fits=16), ()),
        (*both(general_fits=15), ("general",)),
    ],
)
def test_each_part_of_the_rule_has_its_limit(
    helped: Standing, alone: Standing, expected: tuple[str, ...]
) -> None:
    assert failed_parts(helped, alone) == expected


@pytest.mark.requirement("EVAL-003")
def test_without_the_dictionary_the_general_words_alone_are_decided() -> None:
    assert failed_alone(replace(GOOD, rare_fits=0, general_fits=16)) == ()
    assert failed_alone(replace(GOOD, general_fits=15)) == ("general",)


@pytest.mark.requirement("EVAL-002")
def test_a_part_with_nothing_to_count_does_not_hold() -> None:
    none = Standing(0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0)

    assert failed_parts(none, none) == (
        "rare",
        "several",
        "ordinary",
        "general with entries",
        "adds",
        "usable",
        "general",
    )
    assert failed_alone(none) == ("general",)


@pytest.mark.requirement("EVAL-002")
def test_the_answers_that_may_lack() -> None:
    assert decides(2, alone=False)
    assert not decides(3, alone=False)
    assert decides(1, alone=True)
    assert not decides(2, alone=True)


def test_the_dictionary_is_measured_from_twelve_of_eighteen_words() -> None:
    assert measures(12, 18)
    assert not measures(11, 18)
    assert not measures(0, 0)


@pytest.mark.requirement("EVAL-003")
@pytest.mark.parametrize(
    ("words", "expected"),
    [
        ((Tally(3, 3), Tally(2, 0)), "helps"),
        ((Tally(3, 2), Tally(2, 1)), "helps"),
        ((Tally(3, 1), Tally(2, 1)), "does not help"),
        ((Tally(3, 3), Tally(3, 0), Tally(3, 0)), "does not help"),
        ((Tally(3, 3), Tally(1, 0)), "not shown"),
        ((), "not shown"),
    ],
)
def test_what_help_the_dictionary_gives(words: tuple[Tally, ...], expected: str) -> None:
    assert help_of(words) == expected


# A run with the rule.


def of_kind(case: DictionaryCase, word: str, kind: str) -> bool:
    return any(held.word == word and held.kind == kind for held in case.words)


# Two rare words of the first passage, which the model misses without the entries.
MISSED = [held.word for held in CASES[0].words if held.kind == "rare"]


@pytest.mark.requirement("EVAL-003")
@pytest.mark.parametrize(
    ("repaired", "expected"), [(1, "helps"), (0, "does not help")], ids=["one", "none"]
)
async def test_a_missed_word_that_the_entries_repair_counts_as_help(
    tmp_path: Path, repaired: int, expected: str
) -> None:
    def wrong(said: Said) -> bool:
        missed = said.case == CASES[0] and said.word in MISSED
        return missed and not (said.helped and said.word in MISSED[:repaired])

    results = await run(tmp_path, wrong=wrong)

    assert results.help() == expected
    report = render_dictionary(results)
    assert f"**help: {expected}**" in report
    assert all(f"- {CASES[0].name}, {word}" in report for word in MISSED)


async def test_one_missed_word_shows_no_help(tmp_path: Path) -> None:
    def wrong(said: Said) -> bool:
        return said.case == CASES[0] and said.word == MISSED[0] and not said.helped

    results = await run(tmp_path, wrong=wrong)

    assert results.help() == "not shown"


async def test_a_missed_word_without_an_entry_does_not_count(tmp_path: Path) -> None:
    entries = {key: text for key, text in ENTRIES.items() if key[1] != MISSED[1]}

    def wrong(said: Said) -> bool:
        return said.case == CASES[0] and said.word in MISSED and not said.helped

    results = await run(tmp_path, entries=entries, wrong=wrong)

    assert results.help() == "not shown"
    assert f"- {CASES[0].name}, {MISSED[1]}" in render_dictionary(results)


@pytest.mark.requirement("EVAL-003")
@pytest.mark.parametrize(("fewer", "failed"), [(1, ()), (2, ("general with entries",))])
async def test_general_words_that_the_entries_harm_fail_whatever_help_says(
    tmp_path: Path, fewer: int, failed: tuple[str, ...]
) -> None:
    general = [held.word for case in CASES for held in case.words if held.kind == "general"]
    seen: Counter[str] = Counter()

    def wrong(said: Said) -> bool:
        if said.case == CASES[0] and said.word in MISSED:
            return not said.helped
        if said.helped and said.word in general[:fewer]:
            # Once, so that the word counts as fewer in one repetition alone.
            seen[said.word] += 1
            return seen[said.word] == 1
        return False

    results = await run(tmp_path, wrong=wrong)

    assert results.help() == "helps"
    assert results.standing("with").general_fits == 18 - fewer
    assert results.decision() == failed
    report = render_dictionary(results)
    assert ("Fails: general words with entries" in report) is bool(failed)


def answers_of(numbers: int, reply: Callable[[Request], Reply], *, helped: bool) -> Change:
    """Apply `reply` to the first `numbers` requests of one variant."""
    seen: list[Request] = []

    def changed(request: Request) -> Reply | None:
        if request.answer is not CheckWithGeneralWords:
            return None
        if ("<dictionary>" in request.content) is not helped:
            return None
        seen.append(request)
        return reply(request) if len(seen) <= numbers else None

    return changed


def timed_out(_: Request) -> Reply:
    return Reply("timed_out")


@pytest.mark.requirement("EVAL-002")
@pytest.mark.parametrize(("lacking", "decided"), [(2, True), (3, False)])
async def test_a_request_without_an_answer_counts_nowhere(
    tmp_path: Path, lacking: int, *, decided: bool
) -> None:
    results = await run(tmp_path, change=answers_of(lacking, timed_out, helped=True))

    assert results.standing("with").entries == 90 - 5 * lacking
    assert results.lacking() == lacking
    assert (results.decision() is not None) is decided
    report = render_dictionary(results)
    assert ("Nothing is decided" in report) is not decided
    assert "timed_out" in report


def unusable_general(request: Request) -> Reply:
    held = written(request)
    first = held.general_words[0].model_copy(update={"options": ("one", "one", "two")})
    return ok(request, held.model_copy(update={"general_words": (first,)}).model_dump_json())


def blank_general(request: Request) -> Reply:
    held = written(request)
    first = held.general_words[0].model_copy(update={"explanation": " "})
    return ok(request, held.model_copy(update={"general_words": (first,)}).model_dump_json())


def general_left_out(request: Request) -> Reply:
    return ok(request, written(request).model_copy(update={"general_words": ()}).model_dump_json())


def without_quote(request: Request) -> Reply:
    held = written(request)
    first = held.words[0].model_copy(update={"passage_quote": "no such words here at all"})
    words = (first, *held.words[1:])
    return ok(request, held.model_copy(update={"words": words}).model_dump_json())


@pytest.mark.parametrize(
    "reply", [unusable_general, blank_general, general_left_out, without_quote]
)
async def test_an_entry_that_the_core_server_would_not_store_does_not_fit(
    tmp_path: Path, reply: Callable[[Request], Reply]
) -> None:
    results = await run(tmp_path, change=answers_of(1, reply, helped=True))

    standing = results.standing("with")
    assert (standing.entries, standing.usable) == (90, 89)
    held = standing.rare_fits + standing.several_fits + standing.ordinary_fits
    assert held + standing.general_fits == 89
    assert results.standing("without") == GOOD
    assert "not usable" in render_dictionary(results)


@pytest.mark.requirement("EVAL-001")
async def test_a_run_stops_at_its_bound_and_continues_with_a_higher_one(tmp_path: Path) -> None:
    whole = Scripted()
    _ = await evaluate_dictionary(Session(whole, tmp_path / "whole", 100), CASES, ENTRIES, PAIRS)
    first = Scripted()

    stopped = await evaluate_dictionary(
        Session(first, tmp_path / "run", 0.8), CASES, ENTRIES, PAIRS
    )

    assert stopped.stopped
    assert stopped.spent <= 0.8
    assert stopped.decision() is None
    assert stopped.help() is None
    report = render_dictionary(stopped)
    assert "stopped at its bound of $0.80" in report
    assert "Nothing is decided" in report
    assert first.requests

    second = Scripted()
    results = await evaluate_dictionary(
        Session(second, tmp_path / "run", 100), CASES, ENTRIES, PAIRS
    )

    assert len(first.requests) + len(second.requests) == len(whole.requests)
    assert results.decision() == ()


@pytest.mark.parametrize(
    ("entries", "cause"),
    [(None, "no file of entries"), (entries_for(11), "11 of the 18 rare and general words")],
    ids=["no file", "too few"],
)
async def test_without_entries_enough_the_general_words_alone_are_decided(
    tmp_path: Path, entries: Entries | None, cause: str
) -> None:
    model = Scripted()

    results = await evaluate_dictionary(Session(model, tmp_path, 100), CASES, entries, PAIRS)

    assert len(model.answers()) == 18
    assert not [one for one in model.answers() if "<dictionary>" in one.content]
    assert results.decision() == ()
    assert results.help() is None
    report = render_dictionary(results)
    assert "The dictionary is not measured" in report
    assert cause in report


@pytest.mark.requirement("EVAL-002")
@pytest.mark.parametrize(("lacking", "decided"), [(1, True), (2, False)])
async def test_a_run_of_one_variant_may_lack_one_answer(
    tmp_path: Path, lacking: int, *, decided: bool
) -> None:
    results = await run(tmp_path, entries=None, change=answers_of(lacking, timed_out, helped=False))

    assert (results.decision() is not None) is decided


async def test_twelve_of_eighteen_words_with_an_entry_ask_both_variants(tmp_path: Path) -> None:
    model = Scripted()

    _ = await evaluate_dictionary(Session(model, tmp_path, 100), CASES, entries_for(12), PAIRS)

    assert len(model.answers()) == 36


async def test_the_report_shows_no_text_of_an_entry(tmp_path: Path) -> None:
    def wrong(said: Said) -> bool:
        return of_kind(said.case, said.word, "rare")

    report = render_dictionary(await run(tmp_path, wrong=wrong))

    assert "invented meaning" not in report
    assert f"Explanation: {WRONG}" in report


# The command.


def page(title: str, content: str, number: int) -> dict[str, object]:
    revision = {"revid": number, "slots": {"main": {"content": content}}}
    return {"pageid": number, "ns": 0, "title": title, "revisions": [revision]}


class Wiktionary:
    """A mock transport that has a page for every title, apart from the missing ones."""

    def __init__(self, *missing: str, status: int = 200) -> None:
        self.requests: list[httpx.Request] = []
        self.missing: tuple[str, ...] = missing
        self.status: int = status

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        heading = "{{=nld=}}" if request.url.host.startswith("nl.") else "==English=="
        pages = [
            {"ns": 0, "title": title, "missing": True}
            if title.lower() in self.missing or title != title.lower()
            else page(title, f"{heading}\n===Noun===\n# invented meaning of {title}\n", number)
            for number, title in enumerate(request.url.params["titles"].split("|"), start=1)
        ]
        return httpx.Response(self.status, json={"batchcomplete": True, "query": {"pages": pages}})


def places(tmp_path: Path, service: Wiktionary) -> Places:
    return Places(
        runs=tmp_path / "out",
        dictionary_entries=tmp_path / "entries.json",
        dictionary_transport=httpx.MockTransport(service),
    )


def command(
    tmp_path: Path,
    name: str,
    environ: dict[str, str],
    service: Wiktionary | None = None,
    model: Scripted | None = None,
) -> int:
    held = model or Scripted()
    return main(
        ["--set", name, "--run", "one"],
        environ,
        lambda _: held,
        places(tmp_path, service or Wiktionary()),
    )


def entries_file(path: Path) -> EntriesFile:
    return EntriesFile.model_validate_json(path.read_text(encoding="utf-8"))


def test_the_lookup_writes_the_entries_without_a_key(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    missing = CASES[0].words[0].word
    service = Wiktionary(missing)

    status = command(
        tmp_path, "dictionary-lookup", {"DOGEAR_DICTIONARY_CONTACT": "example.org"}, service
    )

    assert status == 0
    assert Counter(one.url.host for one in service.requests) == {
        "nl.wiktionary.org": 1,
        "en.wiktionary.org": 1,
    }
    assert all("example.org" in one.headers["user-agent"] for one in service.requests)
    held = entries_file(tmp_path / "entries.json")
    assert held.dictionary
    assert len(held.words) == 30
    found = {one.word: one for one in held.words}
    assert found[missing].text is None
    other = found[CASES[0].words[1].word]
    assert "invented meaning" in (other.text or "")
    assert other.sources
    said = capsys.readouterr().out
    assert "29 of 30 words have an entry" in said
    assert f"{CASES[0].language}: {missing}" in said


def test_a_lookup_without_an_answer_fails_with_the_code_and_writes_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    service = Wiktionary(status=429)

    status = command(tmp_path, "dictionary-lookup", {}, service)

    assert status != 0
    assert "dictionary_unavailable" in capsys.readouterr().err
    assert not (tmp_path / "entries.json").exists()
    assert len(service.requests) == 1


def test_a_run_of_the_command_takes_the_entries_and_writes_its_report(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert command(tmp_path, "dictionary-lookup", {}) == 0
    model = Scripted()

    status = command(tmp_path, "dictionary", {"ANTHROPIC_API_KEY": "test-key"}, model=model)

    assert status == 0
    assert len(model.answers()) == 36
    report = (tmp_path / "out" / "one" / "report.md").read_text(encoding="utf-8")
    assert report.startswith("# Evaluation of the dictionary")
    assert report in capsys.readouterr().out


def test_a_run_without_a_file_of_entries_asks_one_variant(tmp_path: Path) -> None:
    model = Scripted()

    status = command(tmp_path, "dictionary", {"ANTHROPIC_API_KEY": "test-key"}, model=model)

    assert status == 0
    assert len(model.answers()) == 18


def test_a_run_with_entries_of_other_words_does_not_start(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert command(tmp_path, "dictionary-lookup", {}) == 0
    path = tmp_path / "entries.json"
    held = entries_file(path)
    first = held.words[0].model_copy(update={"word": "otherword"})
    changed = held.model_copy(update={"words": (first, *held.words[1:])})
    _ = path.write_text(changed.model_dump_json(), encoding="utf-8")
    model = Scripted()

    status = command(tmp_path, "dictionary", {"ANTHROPIC_API_KEY": "test-key"}, model=model)

    assert status != 0
    assert not model.requests
    assert not (tmp_path / "out").exists()
    assert "other words" in capsys.readouterr().err


def test_a_run_needs_a_key(tmp_path: Path) -> None:
    assert command(tmp_path, "dictionary", {}) != 0
    assert not (tmp_path / "out").exists()
