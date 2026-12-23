from pathlib import Path

import pytest
from pydantic import ValidationError

from evals.cases import TEXTS, load_judge_pairs, load_text, load_texts
from evals.tests.samples import SESSION_2, cases, essential_points, summaries, write_text


def test_a_text_is_loaded_with_its_sessions_and_cases(tmp_path: Path) -> None:
    text = load_text(write_text(tmp_path))

    assert (text.name, text.language, text.session_2) == ("sample", "en", SESSION_2)
    assert [summary.kind for summary in text.summaries] == [
        "complete",
        "missing",
        "mistake",
        "invented",
    ]


def broken(change: str, value: str) -> dict[str, object]:
    points, held = essential_points(), summaries()
    match change:
        case "quote":
            points[0]["quote"] = value
        case "planted":
            held[2]["fault"] = {"description": "d", "planted": value, "quote": "A crow tapped"}
        case "language":
            held[0]["language"] = value
        case "summaries":
            del held[0]
        case "fault":
            del held[1]["fault"]
        case _:
            raise AssertionError(change)
    return cases() | {"essential_points": points, "summaries": held}


@pytest.mark.parametrize(
    ("change", "value"),
    [
        ("quote", "the fox dropped a map"),
        ("quote", "map"),
        ("planted", "a horse came"),
        ("language", "xx"),
        ("summaries", ""),
        ("fault", ""),
    ],
    ids=["absent", "twice", "not in the summary", "language", "a kind missing", "no fault"],
)
def test_cases_that_cannot_be_scored_are_refused(tmp_path: Path, change: str, value: str) -> None:
    directory = write_text(tmp_path, content=broken(change, value))

    with pytest.raises(ValidationError):
        _ = load_text(directory)


def test_the_four_texts_load_and_have_their_size() -> None:
    texts = load_texts(TEXTS)

    assert sorted(text.language for text in texts) == ["en", "fr", "nl", "nl"]
    for text in texts:
        for session in (text.session_1, text.session_2):
            assert 600 <= len(session.split()) <= 1200, text.name
        assert 5 <= len(text.essential_points) <= 8, text.name


def test_the_judge_is_tested_on_twelve_pairs_of_both_kinds() -> None:
    pairs = load_judge_pairs()

    assert len(pairs) == 12
    assert {pair.same for pair in pairs} == {True, False}
