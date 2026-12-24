from pathlib import Path

import pytest
from pydantic import ValidationError

from evals.cases import load_judge_pairs
from evals.story_cases import JUDGE_PAIRS, STORIES, load_stories, load_story
from evals.tests.story_samples import SESSIONS, summaries, write_story


def test_a_story_is_loaded_with_its_four_reading_sessions_and_its_cases(tmp_path: Path) -> None:
    story = load_story(write_story(tmp_path))

    assert (story.name, story.language) == ("sample", "en")
    assert story.sessions == SESSIONS
    assert (story.earlier, story.last) == (SESSIONS[:3], SESSIONS[3])
    assert [summary.kind for summary in story.summaries] == [
        "complete",
        "mistake",
        "mistake",
        "missing",
        "interpretation",
    ]


def broken(change: str) -> list[dict[str, object]]:
    held = summaries()
    fault: dict[str, object] = {
        "description": "d",
        "planted": "that she had stolen",
        "session": 1,
        "quote": "He had asked her to hide it",
    }
    match change:
        case "quote of another session":
            held[1]["fault"] = fault | {"session": 2}
        case "a mistake about the last session":
            held[1]["fault"] = fault | {"session": 4, "quote": "The miller wept"}
        case "a session that does not exist":
            held[1]["fault"] = fault | {"session": 5}
        case "planted words absent":
            held[1]["fault"] = fault | {"planted": "that she had bought"}
        case "a missing event with planted words":
            held[3]["fault"] = fault
        case "a complete summary with a fault":
            held[0]["fault"] = fault
        case "an interpretation that is not in the summary":
            held[4]["interpretation"] = "I think he was cold"
        case "no interpretation":
            del held[4]["interpretation"]
        case "one mistake":
            del held[1]
        case _:
            raise AssertionError(change)
    return held


@pytest.mark.parametrize(
    "change",
    [
        "quote of another session",
        "a mistake about the last session",
        "a session that does not exist",
        "planted words absent",
        "a missing event with planted words",
        "a complete summary with a fault",
        "an interpretation that is not in the summary",
        "no interpretation",
        "one mistake",
    ],
)
def test_cases_that_cannot_be_scored_are_refused(tmp_path: Path, change: str) -> None:
    directory = write_story(tmp_path, held=broken(change))

    with pytest.raises(ValidationError):
        _ = load_story(directory)


def test_the_three_stories_load_and_have_their_size() -> None:
    stories = load_stories(STORIES)

    assert sorted(story.language for story in stories) == ["en", "fr", "nl"]
    for story in stories:
        for session in story.sessions:
            assert 850 <= len(session.split()) <= 1250, story.name


def test_the_judge_of_the_stories_is_tested_on_pairs_of_both_kinds() -> None:
    pairs = load_judge_pairs(JUDGE_PAIRS)

    assert len(pairs) == 12
    assert sum(pair.same for pair in pairs) == 6
