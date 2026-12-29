"""The evaluation of pages: the measures, the rule, the pictures and what a run leaves behind."""

import asyncio
import json
from collections.abc import Callable
from dataclasses import replace
from fractions import Fraction
from pathlib import Path

import pytest

from evals.__main__ import Places, main
from evals.models import HAIKU, Reply, Request
from evals.page_decision import (
    Decision,
    Repetition,
    Standing,
    Turning,
    Upright,
    decide,
    keeps,
    line_of,
    needs_new_framing,
)
from evals.page_pictures import (
    SIPS,
    Box,
    Crop,
    PictureError,
    Sips,
    bmp_arguments,
    crop_of,
    jpeg_arguments,
)
from evals.page_report import render_pages
from evals.page_variants import CANDIDATE_FRAMING, PRESENT
from evals.pages import (
    PageResults,
    SaidPage,
    evaluate_pages,
    in_order,
    load_views,
    orientation_of,
    words_of,
)
from evals.session import Row, Session
from evals.underlines import PhotosError

# Invented words: the words of real pages stay out of the repository.
FIRST = "meadowlark thimble bramble lantern\nquiver satchel gossamer kettle"
SECOND = "hazel pebble otter willow"
NAMES = ("secret-title-one.heic", "secret-title-two.jpg")
PAGES = [{"number": 1, "framing": "whole"}, {"number": 2, "framing": "whole"}]
REGION = {
    "box": [0.0, 0.0, 0.5, 1.0],
    "pages": [{"number": 1, "framing": "clipped"}, {"number": 2, "framing": "whole"}],
}
EDGES = {0: "top", 90: "right", 180: "bottom", 270: "left"}


def write_photos(directory: Path, key: object = None) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    for name in NAMES:
        _ = (directory / name).write_bytes(b"a photo")
    if key is None:
        photos = [{"file": name, "pages": PAGES, "regions": [REGION]} for name in NAMES]
        key = {"language": "nl", "photos": photos}
    text = key if isinstance(key, str) else json.dumps(key)
    _ = (directory / "pages.json").write_text(text, encoding="utf-8")
    return directory


class StandInPictures:
    """A picture that names its photo, its turn and whether it is cut."""

    async def picture(self, photo: Path, degrees: int, box: Box | None) -> bytes:
        number = NAMES.index(photo.name) + 1
        return f"{number} {degrees} {int(box is not None)}".encode()


def page(number: int, text: str, **changed: str) -> dict[str, object]:
    said: dict[str, object] = {
        "number": number,
        "text": text,
        "framing": "whole",
        "legibility": "clear",
        "orientation": "top",
    }
    return said | changed


type Answer = Callable[[str, int, int, int], list[dict[str, object]] | None]


def read_well(variant: str, _photo: int, degrees: int, cut: int) -> list[dict[str, object]]:
    pages = [
        page(1, FIRST, framing="clipped" if cut else "whole", orientation=EDGES[degrees]),
        page(2, SECOND, orientation=EDGES[degrees]),
    ]
    if variant == PRESENT.name:
        return [{k: v for k, v in one.items() if k != "orientation"} for one in pages]
    return pages


class Reads:
    """A model that answers each picture of `StandInPictures`."""

    def __init__(self, answer: Answer = read_well) -> None:
        self.answer: Answer = answer
        self.requests: list[Request] = []

    async def ask(self, request: Request) -> Reply:
        self.requests.append(request)
        assert request.image is not None
        photo, degrees, cut = map(int, request.image.split())
        variant = "orientation" if '"orientation"' in request.schema() else "present"
        if CANDIDATE_FRAMING in request.content:
            variant = "framing"
        pages = self.answer(variant, photo, degrees, cut)
        if pages is None:
            return Reply("cut")
        text = json.dumps({"pages": pages})
        return Reply("ok", text, request.model, "end_turn", 2000, 500)


async def run(tmp_path: Path, model: Reads, bound: float = 100.0) -> PageResults:
    photos = write_photos(tmp_path / "photos")
    views = await load_views(str(photos), StandInPictures())
    return await evaluate_pages(Session(model, tmp_path / "run", bound), views)


# A run.


async def test_each_photo_is_read_upright_turned_and_cut_by_three_variants(
    tmp_path: Path,
) -> None:
    model = Reads()

    results = await run(tmp_path, model)

    # Two photos, four turns and one region each, three variants, three repetitions.
    assert len(model.requests) == 2 * 5 * 3 * 3
    assert {request.model for request in model.requests} == {HAIKU}
    assert results.decision() == Decision(asked=True, line="turn", new_framing=False)
    report = render_pages(results)
    assert "Turn or tell: **turn**" in report
    assert "Right edge named" in report


@pytest.mark.requirement("EVAL-005")
async def test_the_words_of_a_turned_photo_are_compared_with_the_upright_reading(
    tmp_path: Path,
) -> None:
    def answer(variant: str, photo: int, degrees: int, cut: int) -> list[dict[str, object]]:
        pages = read_well(variant, photo, degrees, cut)
        if degrees == 90:
            lines = FIRST.split("\n")
            pages[0]["text"] = "\n".join(reversed(lines))
        return pages

    results = await run(tmp_path, Reads(answer))

    swapped = results.turned("orientation", 1, 90)
    assert [total for _, total in swapped] == [12, 12]
    assert all(matched < total for matched, total in swapped)
    assert results.turned("orientation", 1, 180) == [(12, 12), (12, 12)]
    assert "24 of 24 (100.0 %)" in render_pages(results)


def said(number: int, text: str) -> SaidPage:
    return SaidPage(number=number, text=text, framing="whole", legibility="clear")


@pytest.mark.requirement("EVAL-005")
def test_only_the_order_of_the_words_counts() -> None:
    upright = words_of([said(1, FIRST), said(2, SECOND)])
    first_line, second_line = FIRST.split("\n")

    assert in_order(upright, words_of([said(1, FIRST), said(2, SECOND)])) == (12, 12)
    # The pages in the other order on the photo.
    assert in_order(upright, words_of([said(2, SECOND), said(1, FIRST)])) == (12, 12)
    swapped = words_of([said(1, f"{second_line}\n{first_line}"), said(2, SECOND)])
    assert len(swapped) == len(upright)
    assert in_order(upright, swapped) == (8, 12)
    assert in_order(upright, words_of([said(1, first_line), said(2, SECOND)])) == (8, 12)


@pytest.mark.parametrize(
    ("pages", "orientation"),
    [
        ([("one", "left"), ("two", "left")], "left"),
        ([("one", "left"), ("two", "right")], "top"),
        ([("one", "right"), ("", "left")], "right"),
        ([("", "left")], "top"),
        ([("one", "crooked")], "top"),
        ([], "top"),
    ],
    ids=["both", "they differ", "a page without words", "no words", "another word", "no page"],
)
def test_a_photo_stands_as_all_its_pages_with_words_do(
    pages: list[tuple[str, str]], orientation: str
) -> None:
    held = [
        SaidPage(number=None, text=t, framing="whole", legibility="clear", orientation=o)
        for t, o in pages
    ]

    assert orientation_of(held) == orientation


# The rule.

RIGHT = Upright(numbers=10, whole=10, not_clear=0)
NOISE = Fraction(99, 100)
ALL_TURNED = Turning(turned=20, edge_right=20, called_not_upright=20, upright_called_turned=0)
GOOD = Repetition(1, RIGHT, RIGHT, NOISE, ALL_TURNED, cut_clipped=10)


def standing(*changed: Repetition, base: Repetition = GOOD) -> Standing:
    return Standing("orientation", (*changed, *[base] * (3 - len(changed))))


def own(**changed: int) -> Repetition:
    return replace(GOOD, own=replace(RIGHT, **changed))


@pytest.mark.requirement("EVAL-003")
@pytest.mark.parametrize(
    ("held", "kept"),
    [
        (standing(), True),
        (standing(own(numbers=9), own(numbers=9), own(numbers=9)), True),
        (standing(own(numbers=8)), False),
        (standing(own(whole=9), own(whole=9)), True),
        (standing(own(whole=8)), False),
        (standing(own(whole=9), own(whole=9), own(whole=9)), False),
        (standing(own(not_clear=1), own(not_clear=1)), True),
        (standing(own(not_clear=2)), False),
        (standing(own(not_clear=1), own(not_clear=1), own(not_clear=1)), False),
        (standing(replace(GOOD, agreement=NOISE - Fraction(1, 100))), True),
        (standing(replace(GOOD, agreement=NOISE - Fraction(11, 1000))), False),
        (standing(replace(GOOD, agreement=None)), False),
    ],
    ids=[
        "as present",
        "one number fewer each time",
        "two numbers fewer once",
        "one whole page fewer twice",
        "two whole pages fewer once",
        "three whole pages fewer in all",
        "one page more unclear twice",
        "two pages more unclear once",
        "three pages more unclear in all",
        "one point below the noise",
        "more below the noise",
        "no text",
    ],
)
def test_the_orientation_is_asked_only_where_it_keeps_what_present_does(
    held: Standing, *, kept: bool
) -> None:
    assert keeps(held, NOISE) is kept


@pytest.mark.requirement("EVAL-003")
def test_more_whole_pages_called_clipped_do_not_pass() -> None:
    fewer = own(whole=8)

    assert not keeps(standing(fewer, fewer, fewer), NOISE)


def turning(edge: int, not_upright: int, upright: int = 1) -> Repetition:
    return replace(GOOD, turning=Turning(20, edge, not_upright, upright))


@pytest.mark.requirement("EVAL-003")
@pytest.mark.parametrize(
    ("held", "line"),
    [
        (standing(turning(18, 18), turning(18, 20)), "turn"),
        (standing(turning(17, 18)), "tell"),
        (standing(turning(18, 18, 2)), None),
        (standing(turning(10, 17)), None),
        (standing(turning(0, 18), turning(0, 18), turning(0, 18)), "tell"),
        (standing(replace(GOOD, turning=Turning())), None),
    ],
    ids=[
        "at the bound",
        "one edge too few",
        "two upright photos turned",
        "too few called",
        "called but never right",
        "no turned photo",
    ],
)
def test_the_app_turns_tells_or_neither(held: Standing, line: str | None) -> None:
    assert line_of(held) == line


def framing(
    *gained: int,
    cut_clipped: int = 10,
    agreement: Fraction = NOISE,
    turning: Turning = ALL_TURNED,
) -> Standing:
    """A candidate that judges this many whole pages more in each repetition."""
    held = tuple(
        replace(
            own(whole=8 + gain),
            present=replace(RIGHT, whole=8),
            cut_clipped=cut_clipped,
            agreement=agreement,
            turning=turning,
        )
        for gain in gained
    )
    return Standing("framing", held)


# Two whole pages of ten are not judged whole, with and without the orientation.
JUDGED = replace(own(whole=8), present=replace(RIGHT, whole=8))
ORIENTED = standing(base=JUDGED)


@pytest.mark.requirement("EVAL-003")
@pytest.mark.parametrize(
    ("candidate", "new"),
    [
        (framing(2, 1, 1), True),
        (framing(1, 1, 1), False),
        (framing(2, 2, 0), False),
        (
            Standing(
                "framing", (*framing(2, 1).repetitions, *framing(1, cut_clipped=9).repetitions)
            ),
            True,
        ),
        (
            Standing(
                "framing", (*framing(2, 1).repetitions, *framing(1, cut_clipped=8).repetitions)
            ),
            False,
        ),
        (framing(2, 1, 1, agreement=Fraction(0)), False),
        (framing(2, 1, 1, turning=Turning(20, 0, 20, 0)), False),
    ],
    ids=[
        "four more",
        "three more",
        "none more once",
        "one cut page lost",
        "two cut pages lost",
        "fails rule 1",
        "fails the line of rule 2",
    ],
)
def test_the_framing_gets_a_new_sentence_only_for_a_gain_that_returns(
    candidate: Standing, *, new: bool
) -> None:
    assert needs_new_framing(ORIENTED, candidate, NOISE) is new


@pytest.mark.requirement("EVAL-003")
def test_no_framing_is_chosen_where_the_orientation_failed() -> None:
    failed = standing(turning(0, 0), base=JUDGED)

    assert not needs_new_framing(failed, framing(2, 1, 1), NOISE)


@pytest.mark.requirement("EVAL-003")
def test_two_repetitions_of_three_choose_nothing() -> None:
    two = Standing("orientation", (GOOD, GOOD))

    assert decide(two, two, NOISE) == Decision(asked=False, line=None, new_framing=False)


@pytest.mark.requirement("EVAL-001")
async def test_a_run_that_reaches_its_bound_chooses_nothing(tmp_path: Path) -> None:
    results = await run(tmp_path, Reads(), bound=0.02)

    assert results.stopped
    assert results.spent <= 0.02
    assert results.decision() is None
    report = render_pages(results)
    assert "stopped at its bound of $0.02" in report
    assert "## Outcome" not in report


@pytest.mark.requirement("EVAL-002")
async def test_a_photo_without_an_answer_is_reported_apart(tmp_path: Path) -> None:
    def answer(variant: str, photo: int, degrees: int, cut: int) -> list[dict[str, object]] | None:
        if variant == "present" and photo == 2 and not degrees and not cut:
            return None
        return read_well(variant, photo, degrees, cut)

    results = await run(tmp_path, Reads(answer))

    # The photo that `present` did not answer is left out of the comparisons with it.
    first = results.standing("orientation").repetitions[0]
    assert (first.own.numbers, first.present.numbers) == (2, 2)
    assert results.turned("present", 1, 90) == [(12, 12)]
    report = render_pages(results)
    assert "- photo 2, present: cut, 3" in report


@pytest.mark.requirement("EVAL-004")
def test_a_run_leaves_no_word_of_a_page_no_file_name_and_no_path(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    photos = write_photos(tmp_path / "secret-directory")

    status = main(
        ["--set", "pages", "--photos", str(photos), "--run", "one"],
        {"ANTHROPIC_API_KEY": "test-key"},
        lambda _: Reads(),
        Places(runs=tmp_path / "out"),
        StandInPictures(),
    )

    assert status == 0
    report = (tmp_path / "out" / "one" / "report.md").read_text(encoding="utf-8")
    printed = capsys.readouterr()
    assert report in printed.out
    out = (printed.out + printed.err).casefold()
    assert not [word for word in (FIRST + " " + SECOND).split() if word in out]
    assert "secret" not in out
    assert str(tmp_path).casefold() not in out
    journal = (tmp_path / "out" / "one" / "answers.jsonl").read_text(encoding="utf-8")
    labels = [Row.model_validate_json(line).label for line in journal.splitlines()]
    assert "photo 1 turned 90" in labels
    assert "photo 2 region 1" in labels
    assert "secret" not in journal


def keyed(**changed: object) -> dict[str, object]:
    photo = {"file": NAMES[0], "pages": PAGES}
    return {"language": "nl", "photos": [photo | changed]}


class Unconvertible:
    async def picture(self, photo: Path, degrees: int, box: Box | None) -> bytes:
        del photo, degrees, box
        raise PictureError


@pytest.mark.requirement("EVAL-004")
@pytest.mark.parametrize(
    ("key", "said_line"),
    [
        ("{", "pages.json is broken"),
        ({"language": "nl", "photos": []}, "pages.json is broken"),
        ({"language": "dutch", "photos": [{"file": NAMES[0], "pages": PAGES}]}, "is broken"),
        (keyed(pages=[]), "pages.json is broken"),
        (keyed(pages=[PAGES[0], PAGES[0]]), "pages.json is broken"),
        (keyed(regions=[{"box": [0.5, 0, 0.5, 1], "pages": PAGES}]), "pages.json is broken"),
        (keyed(regions=[{"box": [0, 0, 2, 1], "pages": PAGES}]), "pages.json is broken"),
        (keyed(file="secret-gone.jpg"), "file of photo 1 is missing"),
        (keyed(file="../secret-title-one.heic"), "photo 1 is a path"),
        (keyed(file="secret-title.txt"), "photo 1 is no JPEG"),
    ],
    ids=[
        "no JSON",
        "no photo",
        "no language code",
        "no page",
        "a page twice",
        "a region without a width",
        "a box outside the picture",
        "a missing file",
        "a path",
        "another format",
    ],
)
async def test_a_fault_of_the_key_is_said_in_one_line_without_its_content(
    tmp_path: Path, key: object, said_line: str
) -> None:
    directory = write_photos(tmp_path / "secret-directory", key)

    with pytest.raises(PhotosError) as fault:
        _ = await load_views(str(directory), StandInPictures())

    line = str(fault.value)
    assert said_line in line
    assert "\n" not in line
    assert "secret" not in line


@pytest.mark.requirement("EVAL-004")
@pytest.mark.parametrize(
    ("pictures", "said_line"),
    [
        (Unconvertible(), "The file of photo 1 cannot be converted."),
        (Sips("/secret/nowhere/sips"), "sips is missing"),
    ],
    ids=["no picture", "no sips"],
)
def test_without_its_pictures_no_run_starts(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], pictures: Sips, said_line: str
) -> None:
    photos = write_photos(tmp_path / "secret-directory")
    model = Reads()

    status = main(
        ["--set", "pages", "--photos", str(photos)],
        {"ANTHROPIC_API_KEY": "test-key"},
        lambda _: model,
        Places(runs=tmp_path / "out"),
        pictures,
    )

    error = capsys.readouterr().err
    assert (status, model.requests) == (2, [])
    assert said_line in error
    assert error.count("\n") == 1
    assert "secret" not in error
    assert not (tmp_path / "out").exists()


# The pictures.


@pytest.mark.parametrize("degrees", [90, 180, 270])
def test_a_turn_is_given_to_sips_clockwise(degrees: int) -> None:
    arguments = jpeg_arguments(Path("a.bmp"), Path("a.jpg"), degrees, None)

    assert arguments == (
        *("-s", "format", "jpeg", "-s", "formatOptions", "85"),
        *("-r", str(degrees), "a.bmp", "--out", "a.jpg"),
    )


def test_an_upright_picture_is_neither_turned_nor_cut() -> None:
    assert bmp_arguments(Path("p.heic"), Path("a.bmp")) == (
        *("-s", "format", "bmp", "-Z", "2048", "p.heic", "--out", "a.bmp"),
    )
    arguments = jpeg_arguments(Path("a.bmp"), Path("a.jpg"), 0, None)
    assert "-r" not in arguments
    assert "-c" not in arguments


def test_a_cut_names_its_size_and_its_offset() -> None:
    crop = crop_of((0.25, 0.5, 0.75, 1.0), 400, 200)

    assert crop == Crop(height=100, width=200, y=100, x=100)
    arguments = jpeg_arguments(Path("a.bmp"), Path("a.jpg"), 0, crop)
    assert arguments[6:12] == ("-c", "100", "200", "--cropOffset", "100", "100")


def test_an_offset_of_zero_in_both_becomes_one_because_sips_would_cut_the_centre() -> None:
    assert crop_of((0.0, 0.0, 0.5, 0.5), 400, 200) == Crop(height=100, width=200, y=1, x=1)
    assert crop_of((0.0, 0.0, 1.0, 1.0), 400, 200) == Crop(height=199, width=399, y=1, x=1)


def test_a_cut_from_the_left_edge_down_to_the_bottom_starts_one_pixel_in() -> None:
    # `sips` cuts nothing there and gives the whole picture, with status 0.
    assert crop_of((0.0, 0.5, 1.0, 1.0), 400, 200) == Crop(height=100, width=399, y=100, x=1)
    assert crop_of((0.0, 0.5, 0.5, 1.0), 400, 200) == Crop(height=100, width=200, y=100, x=1)


def test_a_cut_from_the_left_edge_that_ends_above_the_bottom_stays_as_it_is() -> None:
    assert crop_of((0.0, 0.5, 1.0, 0.75), 400, 200) == Crop(height=50, width=400, y=100, x=0)


def bmp(width: int, height: int, *, red_width: int, red_height: int) -> bytes:
    """A white picture of 24 bits with a red block at its top left, its rows top down."""
    red, white = b"\x00\x00\xff", b"\xff\xff\xff"
    rows = b"".join(
        b"".join(red if x < red_width and y < red_height else white for x in range(width))
        for y in range(height)
    )
    fields = [(54 + len(rows), 4), (0, 4), (54, 4), (40, 4), (width, 4), (-height, 4), (1, 2)]
    fields += [(24, 2), (0, 4), (len(rows), 4), (2835, 4), (2835, 4), (0, 4), (0, 4)]
    header = b"".join(value.to_bytes(size, "little", signed=True) for value, size in fields)
    return b"BM" + header + rows


def pixels(data: bytes) -> tuple[int, int, Callable[[int, int], bool]]:
    """The size of a BMP and whether the pixel at a place is red."""
    start, width, height, depth = (
        int.from_bytes(data[at : at + size], "little", signed=True)
        for at, size in ((10, 4), (18, 4), (22, 4), (28, 2))
    )
    stride = (width * depth // 8 + 3) // 4 * 4

    def red(x: int, y: int) -> bool:
        row = y if height < 0 else height - 1 - y
        at = start + row * stride + x * depth // 8
        blue, green, red_part = data[at : at + 3]
        return red_part > 200 and blue < 60 and green < 60

    return width, abs(height), red


@pytest.mark.skipif(not Path(SIPS).is_file(), reason="sips is a tool of macOS")
async def test_sips_turns_clockwise_cuts_at_the_corner_and_leaves_no_tag(tmp_path: Path) -> None:
    photo = tmp_path / "invented.bmp"
    # As long as the longest side, so that no pixel is scaled.
    _ = photo.write_bytes(bmp(2048, 1024, red_width=512, red_height=256))

    turned = await Sips().picture(photo, 90, None)
    cut = await Sips().picture(photo, 0, (0.0, 0.0, 0.25, 0.25))

    width, height, red, tag = await opened(tmp_path / "turned.jpg", turned)
    assert (width, height, tag) == (1024, 2048, "<nil>")
    # The top left of the picture is at its top right after a turn clockwise.
    assert red(1000, 20)
    assert not red(20, 20)
    width, height, red, tag = await opened(tmp_path / "cut.jpg", cut)
    # A quarter of each side, scaled to the longest side only to read it: all red.
    assert (width, tag) == (2048, "<nil>")
    assert red(20, 20)
    assert red(width - 40, height - 40)


async def sips(*arguments: str) -> str:
    process = await asyncio.create_subprocess_exec(SIPS, *arguments, stdout=asyncio.subprocess.PIPE)
    printed, _ = await process.communicate()
    assert process.returncode == 0
    return printed.decode()


async def opened(picture: Path, content: bytes) -> tuple[int, int, Callable[[int, int], bool], str]:
    """The size, the pixels and the orientation tag of a JPEG."""
    written(picture, content)
    tag = (await sips("-g", "orientation", str(picture))).split()[-1]
    out = picture.with_suffix(".bmp")
    _ = await sips(*bmp_arguments(picture, out))
    return (*read_pixels(out), tag)


def written(file: Path, content: bytes) -> None:
    _ = file.write_bytes(content)


def read_pixels(bmp_file: Path) -> tuple[int, int, Callable[[int, int], bool]]:
    return pixels(bmp_file.read_bytes())
