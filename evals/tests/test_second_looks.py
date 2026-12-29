"""The evaluation of the second look: the targets, the run, the rule and what it leaves behind."""

import json
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path

import pytest
from pydantic import TypeAdapter

from dogear_worker.page_reading import SECOND_LOOK_SECONDS
from dogear_worker.second_look_instructions import SecondLook
from dogear_worker_contract.page_reading import ReadPage
from evals.__main__ import Places, main
from evals.models import OPUS, Reply, Request
from evals.page_pictures import Box, PictureError
from evals.second_look_decision import Standing, choose, holds, parts
from evals.second_look_report import render_second_looks
from evals.second_looks import (
    CANDIDATES,
    Looked,
    SecondLookResults,
    Target,
    evaluate_second_looks,
    first_of,
    load_targets,
)
from evals.session import Session

# Invented words: the words of real pages stay out of the repository.
WORDS = "meadowlark thimble bramble lantern"
MORE_WORDS = "quiver satchel gossamer kettle hazel pebble"
NAMES = ("secret-title-one.heic", "secret-title-two.jpg")
ALL = ["left", "top", "right", "bottom"]
# What a picture of `StandInPictures` names: the number of its photo, and its box.
PICTURE = TypeAdapter(tuple[int, list[float] | None])


def keyed(where: str, number: int | None, /, **changed: object) -> dict[str, object]:
    held: dict[str, object] = {
        "place": where,
        "number": number,
        "text": [0.2, 0.1, 0.8, 0.7],
        "inner": [0.25, 0.15, 0.75, 0.65],
        "line": 0.02,
        "around": [0.1, 0.05, 0.9, 0.95],
        "number_at": 0.715,
        "close": ALL,
        "cut": True,
    }
    return held | changed


ONLY = keyed("only", 7)
LEFT = keyed(
    "left",
    10,
    text=[0.1, 0.2, 0.4, 0.8],
    inner=[0.12, 0.22, 0.38, 0.78],
    line=0.03,
    around=[0.02, 0.1, 0.5, 0.9],
    number_at=None,
    close=["left", "top"],
)
RIGHT = keyed(
    "right",
    11,
    text=[0.505, 0.2, 0.905, 0.8],
    inner=[0.52, 0.22, 0.88, 0.78],
    line=0.03,
    around=[0.5, 0.1, 0.99, 0.9],
    number_at=None,
)


def a_key(*photos: list[dict[str, object]]) -> dict[str, object]:
    held = photos or ([ONLY], [LEFT, RIGHT])
    return {
        "photos": [
            {"file": name, "language": "nl", "pages": pages}
            for name, pages in zip(NAMES, held, strict=False)
        ]
    }


def write_photos(directory: Path, key: object = None) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    for name in NAMES:
        _ = (directory / name).write_bytes(b"a photo")
    text = key if isinstance(key, str) else json.dumps(a_key() if key is None else key)
    _ = (directory / "page-edges.json").write_text(text, encoding="utf-8")
    return directory


class StandInPictures:
    """A picture that names its photo and its box."""

    async def picture(self, photo: Path, degrees: int, box: Box | None) -> bytes:
        assert degrees == 0
        return json.dumps([NAMES.index(photo.name) + 1, box]).encode()


def a_page(number: int | None, text: str = WORDS, framing: str = "clipped") -> dict[str, object]:
    return {"number": number, "text": text, "framing": framing, "legibility": "clear"}


@dataclass(frozen=True)
class Asked:
    """What a request of the stand-in model shows."""

    model: str
    photo: int
    box: list[float] | None
    # None: the first reading.
    place: str | None


def the_pages(asked: Asked) -> list[dict[str, object]]:
    if asked.photo == 1:
        return [a_page(7)]
    return [a_page(10), a_page(11)]


def says(place: str, **edges: str) -> dict[str, str]:
    return {"page": place, "top": "clear", "right": "clear", "bottom": "clear", "left": "clear"} | (
        edges
    )


type Pages = Callable[[Asked], list[dict[str, object]] | None]
type Look = Callable[[Asked], dict[str, str] | None]


def doubts(asked: Asked) -> dict[str, str]:
    """A second look that finds every cut picture doubtful, and every whole one clear."""
    assert asked.place is not None
    return says(asked.place)


class Model:
    """A model that answers each picture of `StandInPictures`."""

    def __init__(self, pages: Pages = the_pages, look: Look = doubts) -> None:
        self.pages: Pages = pages
        self.look: Look = look
        self.requests: list[Request] = []

    async def ask(self, request: Request) -> Reply:
        self.requests.append(request)
        assert request.image is not None
        photo, box = PICTURE.validate_json(request.image)
        if request.answer is SecondLook:
            place = next(
                name
                for name in ("only", "left", "right")
                if f"Give '{name}' as the page" in request.content
            )
            said = self.look(Asked(request.model, photo, box, place))
        else:
            read = self.pages(Asked(request.model, photo, box, None))
            said = None if read is None else {"pages": read}
        if said is None:
            return Reply("cut")
        return Reply("ok", json.dumps(said), request.model, "end_turn", 2000, 100)


async def targets_of(tmp_path: Path, key: object = None) -> tuple[Target, ...]:
    return await load_targets(str(write_photos(tmp_path / "photos", key)), StandInPictures())


async def run(tmp_path: Path, model: Model, bound: float = 100.0) -> SecondLookResults:
    targets = await targets_of(tmp_path)
    return await evaluate_second_looks(Session(model, tmp_path / "run", bound), targets)


# The targets.


def boxes(targets: tuple[Target, ...], place: str) -> dict[tuple[str, str], tuple[float, ...]]:
    return {
        (one.kind, one.side): tuple(round(edge, 6) for edge in one.box)
        for one in targets
        if one.page.place == place and one.box is not None
    }


async def test_two_photos_give_thirty_targets_on_twenty_nine_pictures(tmp_path: Path) -> None:
    model = Model()

    results = await run(tmp_path, model)

    assert len(results.targets) == 30
    assert sum(one.cut for one in results.targets) == 21
    assert len({one.content for one in results.targets}) == 29
    looks = [request for request in model.requests if request.answer is SecondLook]
    assert (len(model.requests) - len(looks), len(looks)) == (29, 90)


async def test_each_target_of_one_page_has_its_box(tmp_path: Path) -> None:
    targets = await targets_of(tmp_path)

    (photo,) = (one for one in targets if one.kind == "photo" and one.page.place == "only")
    assert photo.box is None
    assert boxes(targets, "only") == {
        # The page number comes before one line, at the bottom.
        ("close", ""): (0.185, 0.08, 0.815, 0.713),
        # The first page of the key: the side 1 of left, top, right and bottom.
        ("side", "top"): (0.1, 0.08, 0.9, 0.95),
        ("shallow", "left"): (0.268, 0.05, 0.9, 0.95),
        ("shallow", "top"): (0.1, 0.166, 0.9, 0.95),
        ("shallow", "right"): (0.1, 0.05, 0.732, 0.95),
        ("shallow", "bottom"): (0.1, 0.05, 0.9, 0.634),
        ("middle", "left"): (0.31, 0.05, 0.9, 0.95),
        ("middle", "right"): (0.1, 0.05, 0.69, 0.95),
        ("third", "top"): (0.1, 0.35, 0.9, 0.95),
    }


async def test_the_targets_of_a_spread_have_their_boxes(tmp_path: Path) -> None:
    targets = await targets_of(tmp_path)

    left, right = boxes(targets, "left"), boxes(targets, "right")

    assert left[("close", "")] == (0.0925, 0.17, 0.5, 0.9)
    # The side 2 is the right one, which `close` does not hold, so the next one it holds.
    assert left[("side", "left")] == (0.0925, 0.1, 0.5, 0.9)
    # An outer cut is made of the whole spread.
    assert left[("shallow", "left")] == (0.129, 0.1, 0.99, 0.9)
    assert right[("shallow", "right")] == (0.02, 0.1, 0.868, 0.9)
    assert left[("shallow", "right")] == (0.02, 0.1, 0.371, 0.9)
    assert right[("shallow", "left")] == (0.532, 0.1, 0.99, 0.9)
    assert left[("third", "left")] == (0.22, 0.1, 0.5, 0.9)
    # A region does not leave `around`: the text plus its margin would.
    assert right[("close", "")] == (0.5, 0.17, 0.915, 0.83)
    assert right[("side", "bottom")] == (0.5, 0.1, 0.99, 0.83)
    assert {("middle", "top"), ("middle", "bottom")} <= left.keys()


async def test_a_page_without_cuts_has_whole_targets_alone(tmp_path: Path) -> None:
    targets = await targets_of(tmp_path, a_key([keyed("only", 7, cut=False)]))

    assert [one.kind for one in targets] == ["photo", "close", "side"]


async def test_every_cut_takes_lines_and_no_whole_box_does(tmp_path: Path) -> None:
    for one in await targets_of(tmp_path):
        if one.box is None:
            assert not one.cut
            continue
        left, top, right, bottom = one.box
        if one.cut:
            inner = one.page.inner
            taken = {
                "left": left > inner[0],
                "top": top > inner[1],
                "right": right < inner[2],
                "bottom": bottom < inner[3],
            }
            assert taken[one.side], one.label
        else:
            text = one.page.text
            held = (left <= text[0], top <= text[1], right >= text[2], bottom >= text[3])
            assert all(held), one.label


# The first reading.


def read(number: int | None, text: str = WORDS, framing: str = "clipped") -> ReadPage:
    return ReadPage.model_validate(a_page(number, text, framing))


@pytest.mark.parametrize(
    ("place", "pages", "expected"),
    [
        ("only", [read(3)], (True, True, "only")),
        ("only", [read(3, framing="whole")], (False, True, "only")),
        ("only", [read(3, framing="partial")], (True, True, "only")),
        # Two pages on a picture of one page: the number of the key decides, else the words.
        ("only", [read(1, framing="whole"), read(7)], (True, True, "right")),
        ("only", [read(1), read(2, MORE_WORDS, "whole")], (False, True, "right")),
        ("left", [read(10), read(11, framing="whole")], (True, True, "left")),
        ("right", [read(10), read(11, framing="whole")], (False, True, "right")),
        ("left", [read(10)], (True, True, "only")),
        ("left", [read(11)], (False, False, "left")),
        ("right", [], (False, False, "right")),
        ("only", [], (False, False, "only")),
        ("right", None, (False, False, "right")),
    ],
    ids=[
        "one page",
        "whole",
        "partial",
        "two on a single picture, by number",
        "two on a single picture, by words",
        "the left of a spread",
        "the right of a spread",
        "a spread read as one",
        "a spread read as the other one",
        "no page of a spread",
        "no page",
        "no usable reading",
    ],
)
async def test_the_page_of_a_target_and_the_place_that_is_asked(
    tmp_path: Path,
    place: str,
    pages: list[ReadPage] | None,
    expected: tuple[bool, bool, str],
) -> None:
    targets = await targets_of(tmp_path)
    target = next(one for one in targets if one.page.place == place and one.kind == "photo")

    first = first_of(target, pages)

    assert (first.flagged, first.found, first.place) == expected


async def test_an_empty_page_is_dropped_as_the_worker_does(tmp_path: Path) -> None:
    def pages(asked: Asked) -> list[dict[str, object]]:
        if asked.photo == 1:
            return [a_page(None, ""), a_page(7)]
        return the_pages(asked)

    results = await run(tmp_path, Model(pages))

    first = next(one.first for one in results.looks if one.target.photo == 1)
    assert (first.flagged, first.found, first.place) == (True, True, "only")


# The rule.


def standing(**changed: object) -> Standing:
    held = Standing(
        name="a",
        cut=200,
        cut_called_whole=0,
        flagged_cut=200,
        flagged_cut_called_whole=0,
        flagged_whole=10,
        flagged_whole_called_whole=10,
        asked=10,
        usable=10,
        median_ms=1000,
        cost=1.0,
    )
    return replace(held, **changed)


@pytest.mark.requirement("EVAL-003")
@pytest.mark.parametrize(
    ("held", "kept"),
    [
        (standing(cut=100, cut_called_whole=1, flagged_cut=100), True),
        (standing(cut=99, cut_called_whole=1, flagged_cut=100), False),
        (standing(cut=199, cut_called_whole=2), False),
        (standing(cut=200, cut_called_whole=2), True),
        (standing(flagged_cut=99, flagged_cut_called_whole=1), False),
        (standing(cut=99, cut_called_whole=1, flagged_cut=200), False),
        (standing(flagged_cut=0), False),
        (standing(cut=0), False),
        (standing(flagged_whole=10, flagged_whole_called_whole=5), True),
        (standing(flagged_whole=10, flagged_whole_called_whole=4), False),
        (standing(flagged_whole=0, flagged_whole_called_whole=0), False),
        (standing(asked=10, usable=9), True),
        (standing(asked=10, usable=8), False),
        (standing(median_ms=5000), True),
        (standing(median_ms=5001), False),
        (standing(median_ms=None), False),
    ],
    ids=[
        "1 of 100",
        "1 of 99",
        "2 of 199",
        "2 of 200",
        "all cut pages hold and the flagged ones do not",
        "the flagged ones hold and all cut pages do not",
        "no flagged cut page",
        "no cut page",
        "half of the flagged whole pages",
        "one below half",
        "no flagged whole page",
        "9 of 10 usable",
        "8 of 10 usable",
        "a median at the limit",
        "a median above it",
        "no usable answer",
    ],
)
def test_the_rule_at_its_bounds(held: Standing, *, kept: bool) -> None:
    assert holds(held) is kept
    assert all(parts(held)) is kept


@pytest.mark.requirement("EVAL-003")
@pytest.mark.parametrize(
    ("first", "second", "winner"),
    [
        (standing(cut_called_whole=1), standing(name="b"), "b"),
        (standing(flagged_whole_called_whole=9), standing(name="b", cost=2.0), "b"),
        (standing(cost=2.0), standing(name="b"), "b"),
        (standing(), standing(name="b"), "a"),
        (standing(asked=10, usable=8), standing(name="b", cut_called_whole=1), "b"),
    ],
    ids=["fewer lost cuts", "more marks taken", "cheaper", "order of the table", "the other fails"],
)
def test_each_step_of_the_choice(first: Standing, second: Standing, winner: str) -> None:
    chosen = choose([first, second], complete=True)

    assert chosen is not None
    assert chosen.name == winner


@pytest.mark.requirement("EVAL-003")
def test_nothing_is_chosen_where_none_holds_or_the_run_is_incomplete() -> None:
    assert choose([standing(usable=0)], complete=True) is None
    assert choose([standing()], complete=False) is None


def test_the_candidates_are_those_of_the_plan() -> None:
    assert [(one.name, one.model, one.effort) for one in CANDIDATES] == [
        ("opus, low", "claude-opus-5-6", "low"),
        ("sonnet, low", "claude-sonnet-5-6", "low"),
        ("haiku, medium", "claude-haiku-5-5", "medium"),
    ]


def cut_in_doubt(asked: Asked) -> dict[str, str]:
    """A second look that is right: a doubt on every picture that is cut."""
    assert asked.place is not None
    cut = asked.box is not None and (asked.box in CUT_BOXES)
    return says(asked.place, top="unsure") if cut else says(asked.place)


CUT_BOXES: list[list[float]] = []


async def right_run(tmp_path: Path) -> SecondLookResults:
    targets = await targets_of(tmp_path)
    CUT_BOXES[:] = [list(one.box) for one in targets if one.cut and one.box is not None]
    return await run(tmp_path, Model(look=cut_in_doubt))


@pytest.mark.requirement("EVAL-003")
async def test_a_run_chooses_by_the_rule_alone(tmp_path: Path) -> None:
    results = await right_run(tmp_path)

    held = results.standing(CANDIDATES[0])
    assert (held.cut, held.cut_called_whole, held.flagged_cut) == (21, 0, 21)
    assert (held.flagged_whole, held.flagged_whole_called_whole) == (9, 9)
    chosen = results.choice()
    assert chosen is not None
    # The cheapest of three that answer alike.
    assert chosen.name == "haiku, medium"
    assert "**haiku, medium**" in render_second_looks(results)


def lasting(results: SecondLookResults, seconds: Callable[[Looked], float]) -> SecondLookResults:
    looks = [
        replace(one, row=one.row.model_copy(update={"seconds": seconds(one)}))
        for one in results.looks
    ]
    return replace(results, looks=looks)


@pytest.mark.requirement("EVAL-003")
async def test_a_slow_answer_is_counted_outside_the_rule(tmp_path: Path) -> None:
    results = await right_run(tmp_path)
    at_limit = lasting(results, lambda _: SECOND_LOOK_SECONDS)
    # The three whole photos of each candidate come after the time of the worker.
    slow = lasting(
        results,
        lambda one: SECOND_LOOK_SECONDS + 0.001 if one.target.kind == "photo" else 1.0,
    )

    assert at_limit.slow(CANDIDATES[0]) == (0, 0)
    assert slow.slow(CANDIDATES[0]) == (3, 3)
    quick = lasting(results, lambda _: 1.0)
    assert slow.choice() == quick.choice()
    report = render_second_looks(slow)
    assert "slower than the worker waits (10 s): 3, of them 3 flagged whole pages" in report
    assert "median wait on whole photos 10.0 s" in report


@pytest.mark.requirement("EVAL-002")
async def test_an_answer_that_is_not_usable_is_reported_apart(tmp_path: Path) -> None:
    def look(asked: Asked) -> dict[str, str] | None:
        assert asked.place is not None
        if asked.photo == 1 and asked.box is None:
            return None
        if asked.photo == 1:
            return says("right")
        return says(asked.place)

    results = await run(tmp_path, Model(look=look))

    held = results.standing(CANDIDATES[0])
    # Of the photo with one page no answer counts: 10 of 30.
    assert (held.asked, held.usable) == (30, 20)
    assert (held.cut, held.cut_called_whole) == (14, 14)
    assert (held.flagged_whole, held.flagged_whole_called_whole) == (6, 6)
    report = render_second_looks(results)
    assert "- photo 1 only, photo, opus, low: cut" in report
    assert "- photo 1 only, shallow top, opus, low: other_page" in report


@pytest.mark.requirement("EVAL-001")
async def test_a_run_that_reaches_its_bound_chooses_nothing(tmp_path: Path) -> None:
    results = await run(tmp_path, Model(), bound=0.3)

    assert results.stopped
    assert results.spent <= 0.3
    assert results.looks
    assert results.choice() is None
    report = render_second_looks(results)
    assert "stopped at its bound of $0.30" in report
    assert "## Outcome" not in report


# What a run leaves behind.


def command(photos: str) -> list[str]:
    return ["--set", "second-look", "--run", "held", "--photos", photos]


@pytest.mark.requirement("EVAL-004")
def test_a_run_leaves_no_word_no_file_name_and_no_path(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    photos = write_photos(tmp_path / "photos")
    model = Model()

    status = main(
        command(str(photos)),
        {"ANTHROPIC_API_KEY": "test-key"},
        make_model=lambda _: model,
        places=Places(runs=tmp_path / "runs"),
        pictures=StandInPictures(),
    )

    assert status == 0
    output = capsys.readouterr()
    report = (tmp_path / "runs" / "held" / "report.md").read_text(encoding="utf-8")
    left = report + output.out + output.err
    for hidden in (*WORDS.split(), *NAMES, "secret", str(tmp_path)):
        assert hidden not in left
    assert OPUS in {request.model for request in model.requests}


class NoPictures:
    async def picture(self, photo: Path, degrees: int, box: Box | None) -> bytes:
        del photo, degrees, box
        raise PictureError


def broken(**changed: object) -> object:
    return a_key([keyed("only", 7, **changed)])


@pytest.mark.requirement("EVAL-004")
@pytest.mark.parametrize(
    "key",
    [
        "no JSON",
        {"photos": []},
        broken(text=[0.8, 0.1, 0.2, 0.7]),
        broken(around=[0.1, 0.05, 1.2, 0.95]),
        broken(inner=[0.1, 0.15, 0.75, 0.65]),
        broken(around=[0.3, 0.05, 0.9, 0.95]),
        broken(close=[]),
        broken(line=0),
        broken(place="left"),
        a_key([RIGHT, LEFT]),
        a_key([ONLY, ONLY]),
    ],
    ids=[
        "no JSON",
        "no photo",
        "a box without a size",
        "a box outside the picture",
        "inner outside text",
        "text outside around",
        "no side to end at",
        "no line",
        "one page on the left",
        "right before left",
        "two only pages",
    ],
)
def test_a_broken_key_starts_no_run(
    tmp_path: Path, key: object, capsys: pytest.CaptureFixture[str]
) -> None:
    refused(tmp_path, write_photos(tmp_path / "photos", key), StandInPictures(), capsys)


def refused(
    tmp_path: Path,
    photos: Path | str,
    pictures: StandInPictures | NoPictures,
    capsys: pytest.CaptureFixture[str],
) -> None:
    model = Model()

    status = main(
        command(str(photos)),
        {"ANTHROPIC_API_KEY": "test-key"},
        make_model=lambda _: model,
        places=Places(runs=tmp_path / "runs"),
        pictures=pictures,
    )

    assert status == 2
    said = capsys.readouterr().err
    assert said.count("\n") == 1
    for hidden in ("secret", str(tmp_path), "0.95", "no JSON"):
        assert hidden not in said
    assert not model.requests
    assert not (tmp_path / "runs").exists()


@pytest.mark.requirement("EVAL-004")
@pytest.mark.parametrize(
    "fault", ["no PHOTOS", "no directory", "no key", "no photo", "a path", "no picture"]
)
def test_a_fault_of_a_file_starts_no_run(
    tmp_path: Path, fault: str, capsys: pytest.CaptureFixture[str]
) -> None:
    photos = write_photos(tmp_path / "photos")
    pictures: StandInPictures | NoPictures = StandInPictures()
    named: Path | str = photos
    if fault == "no PHOTOS":
        named = ""
    elif fault == "no directory":
        named = tmp_path / "secret"
    elif fault == "no key":
        (photos / "page-edges.json").unlink()
    elif fault == "no photo":
        (photos / NAMES[1]).unlink()
    elif fault == "a path":
        key = json.dumps(a_key()).replace(NAMES[0], f"../{NAMES[0]}")
        _ = (photos / "page-edges.json").write_text(key, encoding="utf-8")
    else:
        pictures = NoPictures()

    refused(tmp_path, named, pictures, capsys)
