"""A whole run on the invented text, with a model that a test scripts."""

import json
from collections.abc import Callable
from pathlib import Path
from typing import override

import pytest

from evals.__main__ import Places, main
from evals.cases import JudgePair, Text, load_text
from evals.instructions import (
    CheckAnswer,
    Covered,
    KeyPoint,
    Missing,
    Misunderstanding,
    Notes,
    Question,
    QuestionLanguages,
    YesNo,
)
from evals.models import CANDIDATES, HAIKU, JUDGE, Model, Reply, Request
from evals.report import render
from evals.run import CONFIGURATIONS, Results, evaluate
from evals.session import Session
from evals.tests.samples import COMPLETE, INVENTED, MISSING, MISTAKE, write_text

PAIRS = (
    *(JudgePair(a=f"owl {number}", b=f"owl {number}", same=True) for number in range(5)),
    *(JudgePair(a=f"owl {number}", b="a fox", same=False) for number in range(5)),
)
QUESTION = Question(
    question="Who came?",
    options=("a", "b", "c"),
    answer=0,
    about="who came",
    passage_quote="A crow tapped on the window",
)


def ideal(content: str) -> CheckAnswer:
    none = CheckAnswer(misunderstandings=(), missing=(), questions=())
    if COMPLETE in content:
        return none
    if MISSING in content:
        quote = "the dog had chewed the corner of the map"
        return CheckAnswer(
            misunderstandings=(),
            missing=(Missing(what="the dog", passage_quote=quote),),
            questions=(),
        )
    planted = "A cat came at night" if MISTAKE in content else "a man gave her a lamp"
    wrong = Misunderstanding(explanation="no", summary_quote=planted, passage_quote="")
    questions = (QUESTION,) if MISTAKE in content else ()
    return CheckAnswer(misunderstandings=(wrong,), missing=(), questions=questions)


def part(content: str, tag: str) -> str:
    return content.partition(f"<{tag}>\n")[2].partition(f"\n</{tag}>")[0]


class Scripted:
    def __init__(self, checks: Callable[[Request], Reply | None] = lambda _: None) -> None:
        self.requests: list[Request] = []
        self.checks: Callable[[Request], Reply | None] = checks

    async def ask(self, request: Request) -> Reply:
        self.requests.append(request)
        match request.answer.__name__:
            case "YesNo":
                given: object = YesNo(
                    yes="<a>" in request.content
                    and part(request.content, "a") == part(request.content, "b")
                )
            case "Notes":
                given = Notes(key_points=(KeyPoint(point="a crow", quote=""),))
            case "Covered":
                given = Covered(numbers=(1,))
            case "QuestionLanguages":
                given = QuestionLanguages(question="nl", options="nl")
            case _:
                scripted = self.checks(request)
                if scripted:
                    return scripted
                given = ideal(request.content)
        assert isinstance(given, YesNo | Notes | Covered | QuestionLanguages | CheckAnswer)
        # Each answer is as long as it may be, so that a bound is reached on the way.
        return Reply(
            "ok", given.model_dump_json(), request.model, "end_turn", 100, request.max_tokens
        )

    def asked(self, answer: type) -> list[Request]:
        return [request for request in self.requests if request.answer is answer]


def texts(tmp_path: Path) -> tuple[Text, ...]:
    return (load_text(write_text(tmp_path / "texts")),)


async def run(tmp_path: Path, model: Model, bound: float = 1000.0) -> Results:
    # A clock that stands still: every configuration waits equally long.
    session = Session(model, tmp_path / "run", bound, clock=lambda: 0.0)
    held = load_text(tmp_path / "texts" / "sample") if (tmp_path / "texts").exists() else None
    return await evaluate(session, (held,) if held else texts(tmp_path), PAIRS)


def test_the_configurations_are_the_two_orders_and_cheaper_notes() -> None:
    assert len(CONFIGURATIONS) == 8
    assert {one.checker for one in CONFIGURATIONS} == set(CANDIDATES)
    assert sum(one.mixed for one in CONFIGURATIONS) == 5
    assert sum(one.notes != one.checker for one in CONFIGURATIONS) == 2


@pytest.mark.requirement("EVAL-003")
async def test_a_run_scores_every_configuration_and_chooses_by_the_rule(tmp_path: Path) -> None:
    results = await run(tmp_path, Scripted())

    assert results.judged == (10, 10)
    assert [len(rounds) for rounds in results.checks.values()] == [3] * 8
    standings = results.standings()
    assert [(one.found, one.faults, one.accused, one.needless) for one in standings] == [
        (3, 3, 0, 0)
    ] * 8
    # The scripted model ties every configuration but in cost.
    assert results.winner is not None
    assert results.winner.checker == HAIKU
    assert results.coverage == dict.fromkeys(CANDIDATES, (2, 4))


async def test_the_winner_alone_is_followed_up(tmp_path: Path) -> None:
    model = Scripted()

    results = await run(tmp_path, model)

    assert len(results.without_earlier) == 3
    # One case has a fault and a summary in another language than the book: its
    # question is in Dutch, as the judge reads it.
    assert results.languages == {"own": (3, 3), "mixed": (0, 3), "book": (0, 3)}


async def test_the_judge_under_nine_in_ten_stops_the_run(tmp_path: Path) -> None:
    class Agreeing(Scripted):
        @override
        async def ask(self, request: Request) -> Reply:
            self.requests.append(request)
            return Reply("ok", '{"yes": true}', request.model, "end_turn", 1, 1)

    model = Agreeing()

    results = await run(tmp_path, model)

    assert results.judged == (5, 10)
    assert {request.model for request in model.requests} == {JUDGE}
    assert results.winner is None
    assert "judge" in render(results)


async def test_the_notes_of_a_session_never_see_the_summary(tmp_path: Path) -> None:
    model = Scripted()

    _ = await run(tmp_path, model)

    for request in model.asked(Notes):
        assert "<summary>" not in request.content
        for summary in (COMPLETE, MISSING, MISTAKE, INVENTED):
            assert summary not in request.content


async def test_a_continued_run_asks_nothing_twice(tmp_path: Path) -> None:
    first = await run(tmp_path, Scripted())
    model = Scripted()

    second = await run(tmp_path, model)

    assert model.requests == []
    assert second.standings() == first.standings()


@pytest.mark.requirement("EVAL-001")
async def test_a_run_at_its_bound_reports_complete_repetitions_only(tmp_path: Path) -> None:
    whole = await run(tmp_path / "whole", Scripted())

    results = await run(tmp_path / "half", Scripted(), bound=whole.spent / 2)

    assert results.stopped
    assert results.spent <= results.bound
    lengths = {len(rounds) for rounds in results.checks.values()}
    assert len(lengths) == 1
    assert max(lengths) < 3
    assert "stopped at its bound" in render(results)


@pytest.mark.requirement("EVAL-002")
async def test_a_check_without_an_answer_is_reported_and_lowers_no_score(tmp_path: Path) -> None:
    def lost(request: Request) -> Reply | None:
        return Reply("timed_out") if MISTAKE in request.content else None

    results = await run(tmp_path, Scripted(lost))

    assert [(one.found, one.faults) for one in results.standings()] == [(2, 2)] * 8
    assert {row.status for row in results.failures} == {"timed_out"}
    report = render(results)
    assert "timed_out" in report
    # One of four cases has no answer: too few to choose by.
    assert results.winner is None
    assert "too few answers" in report


@pytest.mark.requirement("EVAL-003")
async def test_one_repetition_names_no_winner(tmp_path: Path) -> None:
    whole = await run(tmp_path / "whole", Scripted())
    one_round = None
    for share in range(2, 20):
        results = await run(tmp_path / str(share), Scripted(), bound=whole.spent * share / 20)
        if {len(rounds) for rounds in results.checks.values()} == {1}:
            one_round = results

    assert one_round is not None
    assert one_round.winner is None
    assert "fewer than two" in render(one_round)


@pytest.mark.requirement("EVAL-001")
async def test_a_rejected_request_still_gives_a_report(tmp_path: Path) -> None:
    def rejected(_request: Request) -> Reply:
        return Reply("rejected", stop_reason="HTTP 400")

    results = await run(tmp_path, Scripted(rejected))

    assert results.rejected == "HTTP 400"
    assert "rejected a request" in render(results)


async def test_a_judge_that_gives_no_answer_is_not_called_wrong(tmp_path: Path) -> None:
    class Silent(Scripted):
        @override
        async def ask(self, request: Request) -> Reply:
            return Reply("timed_out")

    results = await run(tmp_path, Silent())

    assert results.unanswered == 10
    assert "no answer on 10" in render(results)


async def test_coverage_that_the_bound_cut_short_is_not_reported(tmp_path: Path) -> None:
    whole = await run(tmp_path / "whole", Scripted())

    for share in range(1, 20):
        results = await run(tmp_path / str(share), Scripted(), bound=whole.spent * share / 20)
        assert results.coverage in ({}, whole.coverage)


async def test_the_report_names_the_winner_and_the_limits(tmp_path: Path) -> None:
    report = render(await run(tmp_path, Scripted()))

    for part_of_it in ("Winner", "check-first haiku", "3 of 3", "first choice, not a proof", "$"):
        assert part_of_it in report


def test_without_a_key_nothing_starts(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    def model(_key: str) -> Model:
        raise AssertionError("a model was made")

    status = main(["--run", "one"], {}, model, Places(tmp_path))

    assert status == 2
    assert "ANTHROPIC_API_KEY" in capsys.readouterr().err
    assert list(tmp_path.iterdir()) == []


def test_a_run_writes_its_answers_and_its_report(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _ = write_text(tmp_path / "texts")
    pairs = tmp_path / "pairs.json"
    _ = pairs.write_text(json.dumps([pair.model_dump() for pair in PAIRS]), encoding="utf-8")

    status = main(
        ["--run", "one", "--budget", "5"],
        {"ANTHROPIC_API_KEY": "test-key"},
        lambda _: Scripted(),
        Places(tmp_path / "out", tmp_path / "texts", pairs),
    )

    assert status == 0
    assert (tmp_path / "out" / "one" / "answers.jsonl").exists()
    report = (tmp_path / "out" / "one" / "report.md").read_text(encoding="utf-8")
    assert report in capsys.readouterr().out
    assert "test-key" not in report
