"""The evaluation of underlines: the matching, the rule and what a run leaves behind."""

import json
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path

import pytest

from dogear_worker.underlines import TIME_LIMIT_SECONDS
from evals.__main__ import Places, main
from evals.models import HAIKU, SONNET, Reply, Request
from evals.session import Session
from evals.underline_decision import (
    REPETITIONS,
    Repetition,
    UnderlineStanding,
    choose,
    joins_lines,
    passes,
)
from evals.underline_report import render_underlines
from evals.underlines import (
    Matched,
    Photo,
    PhotosError,
    UnderlineResults,
    evaluate_underlines,
    load_photos,
    matched,
)

# Invented words: the words of real pages stay out of the repository.
MARKED = ("meadowlark", "thimble", "bramble", "lantern", "quiver", "satchel")
MORE = ("gossamer", "kettle", "sleek otter")
FAINT = ("hazel",)
# The words to find: six, two and one entry of two words are 10, and one more makes 11.
LAST = ("pebble",)
UNDERLINED = (MARKED, (*MORE, *LAST), ())
NAMES = ("secret-title-one.jpg", "secret-title-two.jpeg", "secret-title-three.png")


def write_photos(directory: Path, key: object = None) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    for number, name in enumerate(NAMES, start=1):
        _ = (directory / name).write_bytes(f"photo {number}".encode())
    if key is None:
        key = {
            "photos": [
                {"file": name, "underlined": list(words), "faint": list(faint)}
                for name, words, faint in zip(NAMES, UNDERLINED, (FAINT, (), ()), strict=True)
            ]
        }
    text = key if isinstance(key, str) else json.dumps(key)
    _ = (directory / "key.json").write_text(text, encoding="utf-8")
    return directory


class Reads:
    """A model that answers each photo of `write_photos` with the words it is given."""

    def __init__(self, *finds: Sequence[str] | None) -> None:
        self.finds: tuple[Sequence[str] | None, ...] = finds or UNDERLINED
        self.requests: list[Request] = []

    async def ask(self, request: Request) -> Reply:
        self.requests.append(request)
        assert request.image is not None
        found = self.finds[int(request.image.split()[-1]) - 1]
        if found is None:
            return Reply("cut")
        text = json.dumps({"words": list(found)})
        return Reply("ok", text, request.model, "end_turn", 4000, 100)


async def run(
    tmp_path: Path, model: Reads, bound: float = 100.0, seconds: float = 1.0
) -> UnderlineResults:
    photos = load_photos(str(write_photos(tmp_path / "photos")))
    ticks = iter(range(10_000))
    session = Session(model, tmp_path / "run", bound, clock=lambda: next(ticks) * seconds)
    return await evaluate_underlines(session, photos)


# The matching.


@pytest.mark.parametrize(
    ("underlined", "finds", "found"),
    [
        (("Meadowlark,",), ("meadowlark",), 1),
        (("meadowlark",), ("MEADOWLARK.",), 1),
        (("meadowlark",), ("meadow-\nlark",), 1),
        (("sleek otter",), ("sleek otter",), 2),
        (("sleek otter",), ("otter", "sleek"), 2),
        (("sleek otter",), ("otter",), 0),
        (("thimble",), (), 0),
    ],
    ids=[
        "punctuation",
        "case",
        "a divided word",
        "two words as one find",
        "two words as two finds",
        "half of two words",
        "nothing found",
    ],
)
def test_a_word_is_found_as_a_quote_is_compared(
    underlined: tuple[str, ...], finds: tuple[str, ...], found: int
) -> None:
    held = matched(underlined, (), finds)

    words = sum(len(entry.split()) for entry in underlined)
    assert (held.found, held.missed, held.false_finds) == (found, words - found, 0)


def test_a_find_with_more_words_than_its_entry_is_false_and_finds_nothing() -> None:
    assert matched(("thimble",), (), ("a thimble",)) == Matched(0, 1, 0, 0, 1)


def test_a_find_that_is_said_twice_counts_once() -> None:
    assert matched(("thimble",), (), ("thimble", "Thimble", "kettle", "kettle.")) == Matched(
        1, 0, 0, 0, 1
    )


def test_a_faint_word_is_counted_apart_and_is_never_a_false_find() -> None:
    assert matched(("thimble",), ("hazel",), ("thimble", "hazel")) == Matched(1, 0, 1, 1, 0)
    assert matched(("thimble",), ("hazel",), ("thimble",)) == Matched(1, 0, 0, 1, 0)


def test_on_a_page_without_a_mark_every_find_is_false() -> None:
    assert matched((), (), ("thimble", "...")) == Matched(0, 0, 0, 0, 1)


# The rule.

GOOD = Repetition(
    number=1,
    to_find=11,
    found=9,
    faint=1,
    faint_found=0,
    false_finds=1,
    false_on_unmarked=0,
    unanswered=0,
    median_seconds=2.0,
    longest_seconds=TIME_LIMIT_SECONDS,
    cost=0.01,
)


def standing(*changed: Repetition, model: str = HAIKU, cost: float = 0.001) -> UnderlineStanding:
    repetitions = (*changed, *(GOOD for _ in range(REPETITIONS - len(changed))))
    return UnderlineStanding(model, repetitions, cost)


def test_nine_of_eleven_words_one_false_find_and_the_limit_of_the_worker_pass() -> None:
    assert passes(standing())


@pytest.mark.parametrize(
    "failing",
    [
        replace(GOOD, found=8),
        replace(GOOD, false_finds=2),
        replace(GOOD, false_on_unmarked=1),
        replace(GOOD, longest_seconds=TIME_LIMIT_SECONDS + 0.1),
        replace(GOOD, unanswered=1),
        replace(GOOD, to_find=0, found=0),
    ],
    ids=[
        "8 of 11",
        "two false finds",
        "a false find without a mark",
        "too slow",
        "no answer",
        "nothing to find",
    ],
)
def test_one_repetition_that_fails_is_enough_to_fail(failing: Repetition) -> None:
    assert not passes(standing(failing))


def test_fewer_repetitions_than_three_do_not_pass() -> None:
    assert not passes(UnderlineStanding(HAIKU, (GOOD, GOOD), 0.001))


@pytest.mark.requirement("EVAL-003")
def test_of_the_models_that_pass_the_cheaper_one_wins() -> None:
    cheap, dear = standing(cost=0.001), standing(model=SONNET, cost=0.01)

    assert choose([dear, cheap]) == cheap
    assert choose([standing(replace(GOOD, found=8)), dear]) == dear
    assert choose([standing(replace(GOOD, found=8))]) is None


# A run.


async def test_each_photo_is_asked_three_times_of_both_models(tmp_path: Path) -> None:
    model = Reads()

    results = await run(tmp_path, model)

    assert len(model.requests) == 3 * len(NAMES) * 2
    assert {request.model for request in model.requests} == {HAIKU, SONNET}
    assert {request.media_type for request in model.requests} == {"image/jpeg", "image/png"}
    assert {row.label for row in results.rows} == {"photo 1", "photo 2", "photo 3"}
    chosen = results.choice()
    assert chosen is not None
    assert chosen.model == HAIKU
    assert [one.found for one in chosen.repetitions] == [11, 11, 11]


@pytest.mark.requirement("EVAL-002")
async def test_a_photo_without_an_answer_is_reported_apart_and_not_as_missed(
    tmp_path: Path,
) -> None:
    results = await run(tmp_path, Reads(None, UNDERLINED[1], ()))

    first = results.standings()[0].repetitions[0]
    assert (first.to_find, first.found, first.unanswered) == (5, 5, 1)
    assert results.choice() is None
    report = render_underlines(results)
    assert "photo 1" in report
    assert "cut" in report


async def test_a_model_that_answers_too_late_is_not_chosen(tmp_path: Path) -> None:
    results = await run(tmp_path, Reads(), seconds=TIME_LIMIT_SECONDS + 0.5)

    assert results.choice() is None
    report = render_underlines(results)
    assert "FIND_UNDERLINES` stays off" in report
    assert f"more than {TIME_LIMIT_SECONDS:.0f} s fails" in report


@pytest.mark.requirement("EVAL-001")
async def test_a_small_bound_stops_the_run_and_reports(tmp_path: Path) -> None:
    results = await run(tmp_path, Reads(), bound=0.01)

    assert results.stopped
    assert results.spent <= 0.01
    assert results.choice() is None
    assert "stopped at its bound of $0.01" in render_underlines(results)


async def test_the_report_states_first_how_many_photos_it_rests_on(tmp_path: Path) -> None:
    report = render_underlines(await run(tmp_path, Reads()))

    sentence = "Three photos show whether this works at all, and not how often it works."
    assert report.split("\n\n")[1] == sentence


@pytest.mark.requirement("EVAL-004")
def test_a_run_leaves_no_word_of_a_page_no_file_name_and_no_path(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    photos = write_photos(tmp_path / "secret-directory")

    status = main(
        ["--set", "underlines", "--photos", str(photos), "--run", "one"],
        {"ANTHROPIC_API_KEY": "test-key"},
        lambda _: Reads((*MARKED, "stranger"), UNDERLINED[1], ()),
        Places(runs=tmp_path / "out"),
    )

    assert status == 0
    report = (tmp_path / "out" / "one" / "report.md").read_text(encoding="utf-8")
    printed = capsys.readouterr()
    assert report in printed.out
    said = (printed.out + printed.err).casefold()
    entries = (*MARKED, *MORE, *LAST, *FAINT, "stranger")
    words = {word for entry in entries for word in entry.split()}
    assert not [word for word in words if word in said]
    assert "secret" not in said
    assert str(tmp_path).casefold() not in said
    journal = (tmp_path / "out" / "one" / "answers.jsonl").read_text(encoding="utf-8")
    assert "secret" not in journal
    assert 'photo 1"' in journal
    assert "cGhvdG8gMQ" not in journal


# The faults of the directory and of the key.


def keyed(**changed: object) -> dict[str, object]:
    photo = {"file": NAMES[0], "underlined": ["thimble"], "faint": []}
    return {"photos": [photo | changed]}


@pytest.mark.requirement("EVAL-004")
@pytest.mark.parametrize(
    ("key", "said"),
    [
        ("{", "key.json is broken"),
        ({"photos": []}, "key.json is broken"),
        ({"photos": [{"file": NAMES[0]}]}, "key.json is broken"),
        (keyed(faintest=["thimble"]), "key.json is broken"),
        (keyed(underlined=["..."]), "key.json is broken"),
        (keyed(file="secret-gone.jpg"), "file of photo 1 is missing"),
        (keyed(file="../secret-title-one.jpg"), "photo 1 is a path"),
        (keyed(file=".."), "photo 1 is a path"),
        (keyed(file="secret-title.heic"), "photo 1 is no JPEG, PNG or WebP"),
    ],
    ids=[
        "no JSON",
        "no photo",
        "no words",
        "an unknown field",
        "an entry without a letter",
        "a missing file",
        "a path",
        "the directory above",
        "another format",
    ],
)
def test_a_fault_of_the_key_is_said_in_one_line_without_its_content(
    tmp_path: Path, key: object, said: str
) -> None:
    directory = write_photos(tmp_path / "secret-directory", key)

    with pytest.raises(PhotosError) as fault:
        _ = load_photos(str(directory))

    line = str(fault.value)
    assert said in line
    assert "\n" not in line
    assert "secret" not in line
    assert "thimble" not in line


@pytest.mark.parametrize(
    ("given", "said"),
    [("", "PHOTOS is not set"), ("secret-nowhere", "no directory"), (".", "key.json is missing")],
    ids=["no PHOTOS", "no directory", "no key"],
)
def test_without_its_photos_no_run_starts(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], given: str, said: str
) -> None:
    photos = str(tmp_path / given) if given else ""
    model = Reads()

    status = main(
        ["--set", "underlines", "--photos", photos],
        {"ANTHROPIC_API_KEY": "test-key"},
        lambda _: model,
        Places(runs=tmp_path / "out"),
    )

    error = capsys.readouterr().err
    assert (status, model.requests) == (2, [])
    assert said in error
    assert error.count("\n") == 1
    assert "secret" not in error
    assert not (tmp_path / "out").exists()


def test_a_photo_does_not_show_its_bytes(tmp_path: Path) -> None:
    (first, *_) = load_photos(str(write_photos(tmp_path)))

    assert isinstance(first, Photo)
    assert (first.number, first.content, first.media_type) == (1, b"photo 1", "image/jpeg")
    assert "photo 1" not in repr(first)


# Lines that go on under the next line of print.


@pytest.mark.parametrize(
    ("finds", "found", "joined"),
    [
        (("sleek otter",), 2, 1),
        (("Sleek ot-\nter.",), 2, 1),
        (("sleek", "otter"), 2, 0),
        (("a sleek otter",), 0, 0),
        ((), 0, 0),
    ],
    ids=["one entry", "one entry, as compared", "two entries", "more words", "nothing"],
)
def test_an_entry_over_a_line_end_is_joined_as_one_entry_with_exactly_its_words(
    finds: tuple[str, ...], found: int, joined: int
) -> None:
    held = matched(("sleek otter",), (), finds, ("sleek otter",))

    assert (held.found, held.joined) == (found, joined)


async def run_over_line_end(
    tmp_path: Path, over_line_end: Sequence[str], *finds: Sequence[str] | None
) -> UnderlineResults:
    key = {
        "photos": [
            {
                "file": NAMES[0],
                "underlined": ["sleek otter", "thimble"],
                "faint": [],
                "over_line_end": list(over_line_end),
            }
        ]
    }
    photos = load_photos(str(write_photos(tmp_path / "secret-directory", key)))
    ticks = iter(range(10_000))
    session = Session(Reads(*finds), tmp_path / "run", 100, clock=lambda: next(ticks) * 1.0)
    return await evaluate_underlines(session, photos)


@pytest.mark.parametrize(
    ("finds", "joined", "said"),
    [
        (("sleek otter", "thimble"), 3, "passes"),
        (("sleek", "otter", "thimble"), 0, "fails"),
    ],
    ids=["one entry", "two entries"],
)
async def test_a_run_counts_the_joined_entries_and_reports_the_second_rule_apart(
    tmp_path: Path, finds: tuple[str, ...], joined: int, said: str
) -> None:
    results = await run_over_line_end(tmp_path, ["sleek otter"], finds)

    standing = results.standings()[1]
    assert standing.model == SONNET
    assert [one.over_line_end for one in standing.repetitions] == [1, 1, 1]
    assert sum(one.joined for one in standing.repetitions) == joined
    assert results.joins() is (said == "passes")
    # The words are found either way, so the choice of a model holds.
    assert results.choice() is not None
    report = render_underlines(results)
    assert "Over a line end, joined" in report
    assert f"| {joined // 3} of 1 |" in report
    assert f"{joined} of 3 as one entry: {said}" in report


async def test_a_photo_without_an_answer_holds_no_entry_over_a_line_end(tmp_path: Path) -> None:
    results = await run_over_line_end(tmp_path, ["sleek otter"], None)

    assert [one.over_line_end for one in results.standings()[1].repetitions] == [0, 0, 0]
    assert results.joins() is None


async def test_without_an_entry_over_a_line_end_nothing_is_decided_about_it(
    tmp_path: Path,
) -> None:
    results = await run(tmp_path, Reads())

    assert results.joins() is None
    assert "nothing is decided about lines that go on" in render_underlines(results)


@pytest.mark.requirement("EVAL-001")
async def test_a_stopped_run_decides_nothing_about_lines_that_go_on(tmp_path: Path) -> None:
    results = await run(tmp_path, Reads(), bound=0.01)

    assert results.joins() is None


@pytest.mark.requirement("EVAL-003")
@pytest.mark.parametrize(
    ("joined", "total", "passing"),
    [((2, 1, 1), (2, 2, 1), True), ((1, 1, 1), (2, 1, 1), False)],
    ids=["4 of 5", "3 of 4"],
)
def test_at_least_80_percent_of_the_entries_over_a_line_end_are_joined(
    joined: tuple[int, ...], total: tuple[int, ...], *, passing: bool
) -> None:
    repetitions = tuple(
        replace(GOOD, joined=one, over_line_end=of) for one, of in zip(joined, total, strict=True)
    )

    assert joins_lines(UnderlineStanding(SONNET, repetitions, 0.001)) is passing


@pytest.mark.requirement("EVAL-003")
def test_fewer_repetitions_decide_nothing_about_lines_that_go_on() -> None:
    held = replace(GOOD, joined=1, over_line_end=1)

    assert joins_lines(UnderlineStanding(SONNET, (held, held), 0.001)) is None


@pytest.mark.requirement("EVAL-004")
@pytest.mark.parametrize(
    "over_line_end",
    [["quiet badger"], ["thimble"]],
    ids=["not underlined", "one word"],
)
def test_a_fault_of_an_entry_over_a_line_end_is_said_without_its_content(
    tmp_path: Path, over_line_end: list[str]
) -> None:
    key = keyed(underlined=["sleek otter", "thimble"], over_line_end=over_line_end)
    directory = write_photos(tmp_path / "secret-directory", key)

    with pytest.raises(PhotosError) as fault:
        _ = load_photos(str(directory))

    line = str(fault.value)
    assert "key.json is broken" in line
    assert "\n" not in line
    assert not [word for word in ("secret", "badger", "thimble", "otter") if word in line]
