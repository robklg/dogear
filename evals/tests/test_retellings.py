"""The evaluation of retellings: its cases, its requests, its rule and a run."""

import ast
import hashlib
import json
import re
from collections import Counter
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import pytest

from dogear_worker import retelling as worker_retelling
from dogear_worker import story_notes as worker_notes
from dogear_worker.ports import BrokenOutput, NotesWritten, ProviderUnavailable, Told
from dogear_worker.story_note_instructions import STORY_NOTES, StoryNotes
from dogear_worker_contract.retelling import RetellingRequest
from dogear_worker_contract.story_notes import StoryNotesRequest
from evals.__main__ import Places, main
from evals.basic_questions import PASSAGES
from evals.cases import ROOT
from evals.models import JUDGE, Reply, Request
from evals.retelling_decision import (
    RetellingStanding,
    choice,
    failed_parts,
    gain,
)
from evals.retelling_instructions import JUDGE_RETELLING, Judged, judged_content
from evals.retelling_report import render_retellings
from evals.retelling_variants import (
    FREE_NOTES,
    PRESENT_NOTES,
    PRESENT_RETELLING,
    VARIANTS,
    Variant,
    Wording,
    notes_instructions,
    notes_material,
    retelling_asked,
)
from evals.retellings import (
    PAIRS_FILE,
    RETELLING_PASSAGES,
    Case,
    RetellingResults,
    evaluate_retellings,
    judge_passes,
    load_cases,
    load_pairs,
)
from evals.session import Session

CASES = load_cases(PASSAGES, RETELLING_PASSAGES)
PAIRS = load_pairs(PAIRS_FILE)
BY_PAIR = {judged_content(one.reader, one.key, one.notes_material, one.text): one for one in PAIRS}
ESSAYS = ("en-essay", "nl-essay")
STORIES = ("en-tells", "nl-tells")
REASON = "Because of this."

# A wording of the worker that is its own, so no test depends on the wording of today.
OWN_RETELLING = "{reader} is told in {language} as the worker does. "


def tag(content: str, name: str) -> str:
    found = re.search(rf"<{name}>\n(.*?)\n</{name}>", content, re.DOTALL)
    assert found is not None
    return found[1]


def opening(case: Case) -> str:
    return " ".join(case.passage.split()[:8])


def is_free(request: Request) -> bool:
    return request.instructions.startswith("Somebody reads a book")


def is_notes(request: Request) -> bool:
    return request.answer is StoryNotes


def is_judgement(request: Request) -> bool:
    return request.answer is Judged and request.content not in BY_PAIR


def is_retelling(request: Request) -> bool:
    return request.answer not in (StoryNotes, Judged)


def ok(request: Request, text: str) -> Reply:
    return Reply("ok", text, request.model, "end_turn", 1000, 500)


def event(what: str, quote: str) -> dict[str, str]:
    return {"what": what, "why": "", "quote": quote}


def notes_reply(request: Request, events: list[dict[str, str]]) -> Reply:
    question = {"question": "An open question?", "quote": events[0]["quote"] if events else "x"}
    held = {"events": events, "characters": [], "open_questions": [question]}
    return ok(request, json.dumps(held))


def passage_of(request: Request) -> Case:
    (found,) = [case for case in CASES if case.passage in request.content]
    return found


def judgement(
    *, main: bool = True, connected: bool = True, suits: bool = True, adds: bool = False
) -> Judged:
    return Judged(because=REASON, main=main, connected=connected, suits=suits, adds=adds)


type Judge = Callable[[str, str], Judged]
type Change = Callable[[Request], Reply | None]


def all_fit(_variant: str, _case: str) -> Judged:
    return judgement()


class Scripted:
    """Writes notes and retellings that say where they come from to the model alone."""

    def __init__(
        self,
        judge: Judge = all_fit,
        change: Change = lambda _: None,
        pair: Callable[[int, Judged], Judged] = lambda _, held: held,
    ) -> None:
        self.requests: list[Request] = []
        self.judge: Judge = judge
        self.change: Change = change
        self.pair: Callable[[int, Judged], Judged] = pair
        self.told: dict[str, tuple[str, str]] = {}

    def origin(self, request: Request) -> tuple[str, str]:
        """The variant and the case of a request for a retelling."""
        (case,) = [one for one in CASES if opening(one) in request.content]
        if request.instructions.startswith("A child read"):
            return "present", case.name
        return ("both" if "Free note" in request.content else "retelling"), case.name

    async def ask(self, request: Request) -> Reply:
        self.requests.append(request)
        if (changed := self.change(request)) is not None:
            return changed
        if is_notes(request):
            case = passage_of(request)
            kind = "Free" if is_free(request) else "Held"
            events = [
                event(f"{kind} note of {opening(case)}", opening(case)),
                event("An event without its quote", "words that no passage of the set holds"),
            ]
            return notes_reply(request, events)
        if request.answer is Judged:
            if (pair := BY_PAIR.get(request.content)) is not None:
                number = PAIRS.index(pair)
                return ok(request, self.pair(number, pair.expected).model_dump_json())
            variant, case_name = self.told[tag(request.content, "text")]
            return ok(request, self.judge(variant, case_name).model_dump_json())
        text = f"Retold number {len(self.told) + 1}."
        self.told[text] = self.origin(request)
        return ok(request, json.dumps({"text": text}))


async def no_pause(_: float) -> None:
    return


async def run(
    tmp_path: Path, model: Scripted, bound: float = 1000.0, cases: tuple[Case, ...] = CASES
) -> RetellingResults:
    session = Session(model, tmp_path, bound, pause=no_pause)
    return await evaluate_retellings(session, cases, PAIRS)


def test_the_cases_are_the_six_passages_and_two_essays() -> None:
    assert len(CASES) == 8
    essays = [case for case in CASES if case.adult]
    assert sorted(case.name for case in essays) == list(ESSAYS)
    assert sorted(case.language for case in essays) == ["en", "nl"]
    assert {case.tier for case in essays} == {"navigator"}
    assert {case.text for case in essays} == {"argues"}
    for case in essays:
        assert 800 <= len(case.passage.split()) <= 1000
        assert 120 <= len(case.gist.split()) <= 180
        assert case.reader == "an adult"


def test_the_reader_of_a_passage_is_told_by_the_ages_of_its_tier() -> None:
    readers = {case.tier: case.reader for case in CASES if not case.adult}

    assert readers == {
        "starter": "a reader of 8 years or younger",
        "explorer": "a reader of 9 to 11 years",
        "navigator": "a reader of 12 years or older",
    }


class Recorder:
    def __init__(self) -> None:
        self.asked: list[tuple[str, str]] = []

    async def retell(self, instructions: str, material: str) -> Told | ProviderUnavailable:
        self.asked.append((instructions, material))
        return Told("A text.", "claude-sonnet-5-6")


def some_notes() -> StoryNotes:
    return StoryNotes.model_validate(
        {
            "events": [{"what": "A fox came", "why": "it was hungry", "quote": "a fox"}],
            "characters": [{"who": "The fox", "what": "is sly", "quote": "sly"}],
            "open_questions": [],
        }
    )


@pytest.mark.parametrize("variant", ["retelling", "both"])
async def test_a_candidate_asks_word_for_word_as_the_worker(
    monkeypatch: pytest.MonkeyPatch, variant: Variant
) -> None:
    monkeypatch.setattr(worker_retelling, "RETELLING", OWN_RETELLING)
    notes = worker_notes.checked(NotesWritten(some_notes(), "a model"))
    assert not isinstance(notes, BrokenOutput)
    recorder = Recorder()
    request = RetellingRequest(language="nl", notes=notes.notes, youngest=9, oldest=11)

    _ = await worker_retelling.retell(recorder, request)

    ((instructions, material),) = recorder.asked
    assert retelling_asked(variant, "nl", notes.notes, (9, 11)) == (instructions, material)
    assert instructions.startswith("A reader of 9 to 11 years is told in Dutch")


def test_present_asks_with_the_texts_of_the_base_commit_and_with_the_headings() -> None:
    measured = {
        PRESENT_RETELLING: "4262229d341fa0fd9f6db83af6f82884af4abc80adfa91ed6e03d3ebd7bb8426",
        PRESENT_NOTES: "2069f4a829738d67fac5ad4cb70d5029508afb2fb2cc8287663e8a2c9925c6e0",
    }
    assert {text: hashlib.sha256(text.encode()).hexdigest() for text in measured} == measured
    notes = worker_notes.checked(NotesWritten(some_notes(), "a model"))
    assert not isinstance(notes, BrokenOutput)

    instructions, material = retelling_asked("present", "nl", notes.notes, (9, 11))

    assert instructions.startswith(PRESENT_RETELLING.format(language="Dutch"))
    assert material == (
        "<story_notes>\nEvents:\n- A fox came (why: it was hungry)\n"
        "Characters:\n- The fox: is sly\n</story_notes>"
    )


def test_the_worker_writes_notes_in_one_of_the_two_wordings() -> None:
    assert STORY_NOTES in (PRESENT_NOTES, FREE_NOTES)


class Writer:
    def __init__(self) -> None:
        self.asked: list[tuple[str, str]] = []

    async def write_notes(self, instructions: str, material: str) -> NotesWritten:
        self.asked.append((instructions, material))
        return NotesWritten(some_notes(), "claude-sonnet-5-6")


@pytest.mark.parametrize(("wording", "text"), [("present", PRESENT_NOTES), ("free", FREE_NOTES)])
async def test_the_notes_of_a_wording_are_asked_as_the_worker_asks_them(
    monkeypatch: pytest.MonkeyPatch, wording: Wording, text: str
) -> None:
    monkeypatch.setattr(worker_notes, "STORY_NOTES", text)
    case = CASES[0]
    writer = Writer()
    request = StoryNotesRequest(
        language=case.language, passage=[case.passage], earlier=[], absent_before=False
    )

    _ = await worker_notes.write_story_notes(writer, request)

    ((instructions, material),) = writer.asked
    assert notes_instructions(wording, case.language) == instructions
    assert notes_material(case.language, case.passage) == material


def test_the_free_wording_names_no_kind_of_text_and_no_child() -> None:
    for word in ("child", "story", "happened", "argument", "essay", "informative"):
        assert not re.search(rf"\b{word}\b", FREE_NOTES, re.IGNORECASE), word
    assert set(re.findall(r"\{(\w*)\}", FREE_NOTES)) == {"book"}


def test_only_the_variants_take_the_new_retelling_from_the_worker() -> None:
    """When the retelling goes back, the change to the evaluation stays in one module."""
    new = {"instructions_of", "material_of", "RetellingRequest", "VERSION"}
    for path in ROOT.glob("retelling*.py"):
        if path.name == "retelling_variants.py":
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.ImportFrom) and (node.module or "").startswith("dogear"):
                assert not new & {one.name for one in node.names}, path.name


async def test_a_run_asks_notes_retellings_and_judgements(tmp_path: Path) -> None:
    model = Scripted()

    results = await run(tmp_path, model)

    notes = [one for one in model.requests if is_notes(one)]
    retellings = [one for one in model.requests if is_retelling(one)]
    judgements = [one for one in model.requests if is_judgement(one)]
    assert (len(notes), len(retellings), len(judgements)) == (32, 48, 48)
    assert len(model.requests) == 10 + 32 + 48 + 48
    assert Counter(is_free(one) for one in notes) == {True: 16, False: 16}
    assert {one.variant for one in results.retold} == set(VARIANTS)
    assert all(one.state == "judged" for one in results.retold)


async def test_the_order_is_the_check_the_notes_the_retellings_the_judgements(
    tmp_path: Path,
) -> None:
    model = Scripted()

    _ = await run(tmp_path, model)

    order = [
        0 if one.content in BY_PAIR else 1 if is_notes(one) else 2 if is_retelling(one) else 3
        for one in model.requests
    ]
    assert order == sorted(order)


async def test_present_and_retelling_retell_the_same_notes(tmp_path: Path) -> None:
    model = Scripted()

    _ = await run(tmp_path, model)

    held = [one for one in model.requests if is_retelling(one) and "Held note" in one.content]
    present = sorted(one.content for one in held if one.instructions.startswith("A child read"))
    candidate = sorted(one.content for one in held if not one.instructions.startswith("A child"))
    assert len(present) == len(candidate) == 16
    for case in CASES:
        first = opening(case)
        assert [first in one for one in present].count(True) == 2
        assert [first in one for one in candidate].count(True) == 2


async def test_an_event_without_its_quote_and_an_open_question_reach_no_reteller(
    tmp_path: Path,
) -> None:
    model = Scripted()

    results = await run(tmp_path, model)

    for one in model.requests:
        if is_retelling(one):
            assert "without its quote" not in one.content
            assert "An open question?" not in one.content
    assert {held.left_out for held in results.notes.values()} == {1}


async def test_a_judge_sees_neither_the_variant_nor_the_case(tmp_path: Path) -> None:
    model = Scripted()

    _ = await run(tmp_path, model)

    judged = [one for one in model.requests if is_judgement(one)]
    assert all(one.model == JUDGE and one.effort == "low" for one in judged)
    assert {one.max_tokens for one in judged} == {3000}
    for one in judged:
        assert re.findall(r"^<(\w+)>$", one.content, re.MULTILINE) == [
            "reader",
            "key",
            "notes",
            "text",
        ]
        without_key = one.content.replace(tag(one.content, "key"), "")
        for word in (
            "present",
            "retelling",
            "both",
            *(case.name for case in CASES),
            "tells",
            "informs",
            "argues",
            "starter",
            "explorer",
            "navigator",
            "retelling-",
            "story-notes",
            "story_notes",
            "Events:",
            "Characters:",
        ):
            assert not re.search(rf"(?<![\w-]){re.escape(word)}(?![\w])", without_key), word
    readers = {tag(one.content, "reader") for one in judged}
    assert "an adult" in readers
    essay_asked = [
        one
        for one in model.requests
        if is_retelling(one)
        and any(opening(case) in one.content for case in CASES if case.adult)
        and not one.instructions.startswith("A child read")
    ]
    assert len(essay_asked) == 8
    assert all("12 years or older" in one.instructions for one in essay_asked)


def test_the_judge_is_checked_on_ten_pairs_of_two_languages() -> None:
    assert len(PAIRS) == 10
    assert all(40 <= len(pair.key.split()) <= 80 for pair in PAIRS)
    assert sum(not pair.expected.main for pair in PAIRS) == 2


def test_the_judge_is_told_how_connected_counts_where_the_point_is_missed() -> None:
    # Without this, the answer that a pair with a side matter expects does not follow.
    assert "Judge connected on what the text gives, also where main is false" in JUDGE_RETELLING


def wrong_on(field: str, count: int) -> Callable[[int, Judged], Judged]:
    def pair(number: int, held: Judged) -> Judged:
        if number < count:
            return held.model_copy(update={field: not getattr(held, field)})
        return held

    return pair


@pytest.mark.parametrize("field", ["main", "connected", "suits", "adds"])
async def test_a_judge_right_on_nine_of_ten_goes_on(tmp_path: Path, field: str) -> None:
    results = await run(tmp_path, Scripted(pair=wrong_on(field, 1)), cases=CASES[:1])

    assert judge_passes(results.check)
    assert results.notes


@pytest.mark.parametrize("field", ["main", "connected", "suits", "adds"])
async def test_a_judge_right_on_eight_of_ten_stops_the_run(tmp_path: Path, field: str) -> None:
    model = Scripted(pair=wrong_on(field, 2))

    results = await run(tmp_path, model)

    assert not judge_passes(results.check)
    assert not any(is_notes(one) for one in model.requests)
    assert results.decision() is None
    assert "Nothing is decided" in render_retellings(results)


@pytest.mark.parametrize("field", ["main", "connected", "suits", "adds"])
def test_a_judge_that_always_says_the_same_fails(field: str) -> None:
    for said in (True, False):
        right = sum(getattr(pair.expected, field) is said for pair in PAIRS)
        assert right < 9


@pytest.mark.requirement("EVAL-003")
async def test_the_groups_of_the_rule_are_counted_on_the_cases_of_the_set(tmp_path: Path) -> None:
    def judge(_: str, case: str) -> Judged:
        return judgement(connected=case not in ("nl-informs", "en-argues", "en-essay"))

    results = await run(tmp_path, Scripted(judge))

    held = results.standing("retelling")
    assert (held.fits, held.counted) == (10, 16)
    assert (held.without_story_fits, held.without_story) == (6, 12)
    assert (held.adult_fits, held.adult) == (2, 4)
    assert (held.story_fits, held.story) == (4, 4)
    stories = {one.case.name for one in results.retold if one.case.text == "tells"}
    assert stories == set(STORIES)
    others = {one.case.name for one in results.retold if one.case.text != "tells"}
    assert others == {"nl-informs", "en-informs", "nl-argues", "en-argues", *ESSAYS}


def standing(**changed: int) -> RetellingStanding:
    """A candidate that holds, at the limit of nothing."""
    held = RetellingStanding(
        fits=16,
        counted=16,
        without_story_fits=12,
        without_story=12,
        adult_fits=4,
        adult=4,
        story_fits=4,
        story=4,
        adds=0,
        usable=16,
        answers=16,
    )
    return replace(held, **changed)


PRESENT_STANDING = standing()


@pytest.mark.requirement("EVAL-003")
@pytest.mark.parametrize(
    ("changed", "failed"),
    [
        ({"fits": 12}, ()),
        ({"fits": 11}, ("fits",)),
        ({"without_story_fits": 9}, ()),
        ({"without_story_fits": 8}, ("fits without a story",)),
        ({"adult_fits": 3}, ()),
        ({"adult_fits": 2}, ("fits an adult",)),
        ({"story_fits": 3}, ()),
        ({"story_fits": 2}, ("story against present",)),
        ({"adds": 1}, ()),
        ({"adds": 2}, ("adds",)),
        ({"usable": 15}, ()),
        ({"usable": 14}, ("usable",)),
    ],
)
def test_each_part_at_its_limit_and_one_beyond_it(
    changed: dict[str, int], failed: tuple[str, ...]
) -> None:
    assert failed_parts(standing(**changed), PRESENT_STANDING) == failed


@pytest.mark.requirement("EVAL-003")
def test_a_part_with_nothing_to_count_does_not_hold() -> None:
    nothing = standing(
        counted=0,
        fits=0,
        without_story=0,
        without_story_fits=0,
        adult=0,
        adult_fits=0,
        story=0,
        story_fits=0,
        answers=0,
        usable=0,
    )

    assert len(failed_parts(nothing, PRESENT_STANDING)) == 6


@pytest.mark.requirement("EVAL-003")
@pytest.mark.parametrize("answer", ["main", "connected", "suits"])
async def test_a_retelling_without_one_of_three_does_not_fit(tmp_path: Path, answer: str) -> None:
    def judge(_variant: str, _case: str) -> Judged:
        return judgement().model_copy(update={answer: False})

    results = await run(tmp_path, Scripted(judge))

    assert results.standing("retelling").fits == 0


@pytest.mark.requirement("EVAL-003")
@pytest.mark.parametrize(
    ("retelling_holds", "both_holds", "retelling_fits", "both_fits", "chosen"),
    [
        (True, True, 12, 15, "both"),
        (True, True, 12, 14, "retelling"),
        (True, True, 15, 12, "retelling"),
        (True, False, 12, 16, "retelling"),
        (False, True, 16, 12, "both"),
        (False, False, 12, 16, "neither"),
    ],
)
def test_the_choice(
    *, retelling_holds: bool, both_holds: bool, retelling_fits: int, both_fits: int, chosen: str
) -> None:
    assert (
        choice(
            retelling_holds=retelling_holds,
            both_holds=both_holds,
            retelling_fits=retelling_fits,
            both_fits=both_fits,
        )
        == chosen
    )


@pytest.mark.parametrize(
    ("fits", "said"), [(15, "better"), (14, "not shown"), (9, "worse"), (10, "not shown")]
)
def test_gain(fits: int, said: str) -> None:
    assert gain(standing(fits=fits), standing(fits=12)) == said


@pytest.mark.requirement("EVAL-003")
async def test_a_run_chooses_by_the_rule(tmp_path: Path) -> None:
    def judge(variant: str, case: str) -> Judged:
        return judgement(connected=variant != "present" or case in STORIES)

    results = await run(tmp_path, Scripted(judge))

    assert results.decision() == "retelling"
    report = render_retellings(results)
    assert "**The choice: `retelling`.**" in report
    assert "better" in report


def one_without_reply() -> Change:
    """No reply to the first retelling of the candidate `retelling`."""
    seen: list[Request] = []

    def change(request: Request) -> Reply | None:
        if not is_retelling(request) or "Held note" not in request.content:
            return None
        if request.instructions.startswith("A child read"):
            return None
        seen.append(request)
        # A request that timed out is not sent again.
        return Reply("timed_out") if len(seen) == 1 else None

    return change


@pytest.mark.requirement("EVAL-002")
async def test_an_answer_without_a_reply_stands_apart(tmp_path: Path) -> None:
    results = await run(tmp_path, Scripted(change=one_without_reply()))

    held = results.standing("retelling")
    assert results.count("unanswered", "retelling") == 1
    assert (held.counted, held.answers) == (15, 15)
    assert results.decision() is not None


@pytest.mark.requirement("EVAL-002")
async def test_two_without_a_reply_decide_nothing(tmp_path: Path) -> None:
    def change(request: Request) -> Reply | None:
        if not is_retelling(request) or request.instructions.startswith("A child read"):
            return None
        if "Held note" in request.content and opening(CASES[0]) in request.content:
            return Reply("service_error")
        return None

    results = await run(tmp_path, Scripted(change=change))

    assert results.count("unanswered", "retelling") == 2
    assert results.decision() is None
    assert "Nothing is decided" in render_retellings(results)


@pytest.mark.requirement("EVAL-002")
async def test_an_answer_without_a_judgement_stands_apart(tmp_path: Path) -> None:
    def change(request: Request) -> Reply | None:
        if is_judgement(request) and tag(request.content, "text") == "Retold number 1.":
            return ok(request, "no judgement")
        return None

    results = await run(tmp_path, Scripted(change=change))

    assert sum(results.count("unjudged", variant) for variant in VARIANTS) == 1
    assert sum(results.standing(variant).counted for variant in VARIANTS) == 47
    assert results.decision() is not None


@pytest.mark.requirement("EVAL-002")
async def test_an_unusable_retelling_counts_against_its_candidate(tmp_path: Path) -> None:
    def change(request: Request) -> Reply | None:
        of_retelling = is_retelling(request) and "Held note" in request.content
        if (
            of_retelling
            and not request.instructions.startswith("A child read")
            and opening(CASES[0]) in request.content
        ):
            return ok(request, '{"text": "  "}')
        return None

    results = await run(tmp_path, Scripted(change=change))

    held = results.standing("retelling")
    assert (held.counted, held.fits, held.usable, held.answers) == (16, 14, 14, 16)
    assert failed_parts(held, results.standing("present")) == ("usable",)


@pytest.mark.requirement("EVAL-002")
async def test_notes_without_an_event_to_retell_are_unusable(tmp_path: Path) -> None:
    def change(request: Request) -> Reply | None:
        if is_notes(request) and is_free(request):
            return notes_reply(request, [])
        return None

    model = Scripted(change=change)

    results = await run(tmp_path, model)

    assert results.count("unusable", "both") == 16
    assert sum(is_retelling(one) for one in model.requests) == 32


@pytest.mark.requirement("EVAL-001")
async def test_a_run_that_stops_at_its_bound_decides_nothing(tmp_path: Path) -> None:
    results = await run(tmp_path, Scripted(), bound=0.9)

    assert results.stopped
    assert results.decision() is None
    assert "stopped at its bound" in render_retellings(results)


async def test_a_continued_run_asks_neither_notes_nor_present_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ = await run(tmp_path, Scripted())
    monkeypatch.setattr(worker_retelling, "RETELLING", OWN_RETELLING)
    model = Scripted()
    # The retellings of the first run are held, so the new ones are told apart.
    model.told = {f"Retold number {number}.": ("present", "nl-tells") for number in range(1, 49)}

    _ = await run(tmp_path, model)

    assert not any(is_notes(one) for one in model.requests)
    retellings = [one for one in model.requests if is_retelling(one)]
    assert len(retellings) == 32
    assert not any(one.instructions.startswith("A child read") for one in retellings)


async def test_a_run_on_some_cases_decides_nothing(tmp_path: Path) -> None:
    results = await run(tmp_path, Scripted(), cases=CASES[:7])

    assert results.decision() is None


async def test_the_report_shows_what_a_person_judges(tmp_path: Path) -> None:
    results = await run(tmp_path, Scripted())

    report = render_retellings(results)

    for case in CASES:
        assert f"### {case.name}" in report
    assert "Retold number 1." in report
    assert REASON in report
    assert "more than 120" in report
    assert "for want of a quote" in report
    assert "## Limits" in report
    assert "retelling-" in report


@pytest.mark.parametrize("texts", ["", "en-essay,nl-tells"])
def test_a_run_of_the_command_writes_its_report(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], texts: str
) -> None:
    status = main(
        ["--set", "retellings", "--run", "one", "--texts", texts],
        {"ANTHROPIC_API_KEY": "test-key"},
        lambda _: Scripted(),
        Places(runs=tmp_path / "out"),
    )

    assert status == 0
    report = (tmp_path / "out" / "one" / "report.md").read_text(encoding="utf-8")
    assert report.startswith("# Evaluation of retellings")
    assert report in capsys.readouterr().out
    assert ("Nothing is decided" in report) is bool(texts)


def test_a_name_that_no_case_has_is_refused() -> None:
    with pytest.raises(ValueError, match="no such passage"):
        _ = load_cases(PASSAGES, RETELLING_PASSAGES, ("nobody",))
