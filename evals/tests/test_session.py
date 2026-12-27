"""Asking a model: the bound of a run, the journal and the answers that are none."""

import hashlib
import json
from dataclasses import replace
from pathlib import Path

import pytest

from evals.instructions import YesNo
from evals.models import Reply, Request, Status, cost, highest_cost
from evals.session import BoundReachedError, Session, key_of

REQUEST = Request(
    model="claude-opus-5-6",
    effort="medium",
    instructions="Say yes.",
    content="now",
    answer=YesNo,
    max_tokens=8000,
)


def reply(
    text: str = '{"yes": true}', status: Status = "ok", tokens: tuple[int, int] = (1000, 1000)
) -> Reply:
    return Reply(
        status=status,
        text=text,
        served_model=REQUEST.model,
        stop_reason="end_turn",
        input_tokens=tokens[0],
        output_tokens=tokens[1],
    )


class Fake:
    def __init__(self, given: Reply | None = None) -> None:
        self.given: Reply = given or reply()
        self.asked: int = 0

    async def ask(self, request: Request) -> Reply:
        _ = request
        self.asked += 1
        return self.given


def test_the_cost_of_a_request_follows_its_tokens() -> None:
    assert cost("claude-opus-5-6", 1_000_000, 1_000_000) == pytest.approx(24.0)
    assert cost("claude-haiku-5-5", 1_000_000, 0) == pytest.approx(0.1)
    assert highest_cost(REQUEST) > cost(REQUEST.model, 0, REQUEST.max_tokens)


def test_a_request_without_an_image_keeps_its_key() -> None:
    parts = [
        REQUEST.model,
        REQUEST.effort,
        REQUEST.instructions,
        REQUEST.content,
        REQUEST.schema(),
        REQUEST.max_tokens,
        1,
    ]

    assert key_of(REQUEST, 1) == hashlib.sha256(json.dumps(parts).encode()).hexdigest()


def test_each_image_has_a_key_of_its_own() -> None:
    first, second = (replace(REQUEST, image=image) for image in (b"one", b"two"))

    assert len({key_of(request, 1) for request in (REQUEST, first, second)}) == 3


@pytest.mark.requirement("EVAL-001")
def test_an_image_adds_the_most_tokens_that_one_can_be() -> None:
    added = highest_cost(replace(REQUEST, image=b"one")) - highest_cost(REQUEST)

    assert added == pytest.approx(cost(REQUEST.model, 4784, 0))


@pytest.mark.requirement("EVAL-001")
async def test_a_run_stops_before_the_request_that_could_pass_the_bound(tmp_path: Path) -> None:
    model = Fake()
    session = Session(model, tmp_path, bound=highest_cost(REQUEST) + 0.001)
    _ = await session.ask("first", REQUEST)

    with pytest.raises(BoundReachedError):
        _ = await session.ask("second", REQUEST, repetition=2)

    assert (model.asked, session.stopped) == (1, True)
    assert session.spent < session.bound


@pytest.mark.requirement("EVAL-001")
async def test_a_run_that_stopped_asks_no_cheaper_request_either(tmp_path: Path) -> None:
    model = Fake()
    session = Session(model, tmp_path, bound=highest_cost(REQUEST) / 2)
    cheap = Request("claude-haiku-5-5", "medium", "Say yes.", "now", YesNo, 10)

    for request in (REQUEST, cheap):
        with pytest.raises(BoundReachedError):
            _ = await session.ask("any", request)

    assert model.asked == 0


@pytest.mark.requirement("EVAL-001")
async def test_a_lost_request_counts_as_the_most_that_it_could_cost(tmp_path: Path) -> None:
    session = Session(Fake(reply("", "timed_out", (0, 0))), tmp_path, bound=10)

    _ = await session.ask("lost", REQUEST)

    assert session.spent == pytest.approx(highest_cost(REQUEST))


@pytest.mark.requirement("EVAL-001")
async def test_a_continued_run_counts_what_it_spent_before(tmp_path: Path) -> None:
    first = Session(Fake(), tmp_path, bound=10)
    _ = await first.ask("first", REQUEST)

    assert Session(Fake(), tmp_path, bound=10).spent == pytest.approx(first.spent)


async def test_a_continued_run_asks_nothing_twice(tmp_path: Path) -> None:
    model = Fake()
    _ = await Session(model, tmp_path, bound=10).ask("first", REQUEST)

    session = Session(model, tmp_path, bound=10)
    row = await session.ask("first", REQUEST)
    _ = await session.ask("again", REQUEST, repetition=2)

    assert row.text == '{"yes": true}'
    assert model.asked == 2


async def at_once(_seconds: float) -> None:
    return


class Turns:
    def __init__(self, *replies: Reply) -> None:
        self.replies: list[Reply] = list(replies)
        self.asked: int = 0

    async def ask(self, request: Request) -> Reply:
        _ = request
        self.asked += 1
        return self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]


async def test_a_continued_run_asks_again_where_no_answer_came(tmp_path: Path) -> None:
    model = Fake(reply("", "service_error", (0, 0)))
    first = Session(model, tmp_path, bound=10, pause=at_once)
    _ = await first.ask("first", REQUEST)
    _ = await first.ask("first", REQUEST)
    assert model.asked == 3

    _ = await Session(model, tmp_path, bound=10, pause=at_once).ask("first", REQUEST)

    assert model.asked == 6


async def test_a_busy_service_is_asked_again_and_the_wait_is_of_the_answer_alone(
    tmp_path: Path,
) -> None:
    model = Turns(reply("", "service_error", (0, 0)), reply())
    ticks = iter([0.0, 90.0, 100.0, 103.0])
    session = Session(model, tmp_path, bound=10, clock=lambda: next(ticks), pause=at_once)

    row = await session.ask("case", REQUEST)

    assert (row.status, row.seconds, model.asked) == ("ok", 3.0, 2)


@pytest.mark.requirement("EVAL-001")
async def test_a_request_without_an_answer_in_time_is_not_sent_again(tmp_path: Path) -> None:
    model = Turns(reply("", "timed_out", (0, 0)))

    _ = await Session(model, tmp_path, bound=10, pause=at_once).ask("case", REQUEST)

    assert model.asked == 1


async def test_a_continued_run_keeps_a_broken_answer_of_a_candidate_and_not_of_the_judge(
    tmp_path: Path,
) -> None:
    judge = Request("claude-fable-5-2", "low", "Say yes.", "now", YesNo, 4000)
    model = Fake(reply("", "cut"))
    first = Session(model, tmp_path, bound=10)
    for request in (REQUEST, judge):
        _ = await first.ask("case", request)

    second = Session(model, tmp_path, bound=10)
    for request in (REQUEST, judge):
        _ = await second.ask("case", request)

    assert model.asked == 3


@pytest.mark.requirement("EVAL-001")
async def test_a_rejected_request_ends_the_run(tmp_path: Path) -> None:
    session = Session(Fake(reply("", "rejected", (0, 0))), tmp_path, bound=10)
    _ = await session.ask("first", REQUEST)

    with pytest.raises(BoundReachedError):
        _ = await session.ask("second", REQUEST, repetition=2)

    assert session.rejected


async def test_an_answer_with_a_line_separator_is_read_again(tmp_path: Path) -> None:
    text = '{"yes": true, "note\u2028": 1}'
    _ = await Session(Fake(reply(text)), tmp_path, bound=10).ask("case", REQUEST)

    assert [row.text for row in Session(Fake(), tmp_path, bound=10).rows.values()] == [text]


@pytest.mark.requirement("EVAL-002")
@pytest.mark.parametrize(
    ("given", "status"),
    [
        (reply("", "timed_out"), "timed_out"),
        (reply("", "service_error"), "service_error"),
        (reply("", "cut"), "cut"),
        (reply("", "refused"), "refused"),
        (reply("", "other_model"), "other_model"),
        (reply('{"yes": '), "malformed"),
        (reply('{"no": true}'), "malformed"),
    ],
)
async def test_each_way_of_giving_no_answer_is_kept_apart(
    tmp_path: Path, given: Reply, status: Status
) -> None:
    session = Session(Fake(given), tmp_path, bound=10, pause=at_once)

    row = await session.ask("case", REQUEST)

    assert row.status == status
    assert row.parsed(YesNo) is None
    assert [failed.status for failed in session.failures()] == [status]
