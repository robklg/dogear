import pytest
from pydantic import ValidationError

from dogear_worker_contract.story_notes import (
    StoryEvent,
    StoryNotes,
    StoryNotesRequest,
    StoryNotesResponse,
)

EVENT = StoryEvent(what="The fox waits", why="", quote="the fox waits")
NOTES = StoryNotes(events=[EVENT], characters=[], open_questions=[])


def request(passage: list[str], earlier: list[StoryNotes]) -> StoryNotesRequest:
    return StoryNotesRequest(language="nl", passage=passage, earlier=earlier, absent_before=False)


@pytest.mark.requirement("PRIV-002")
def test_a_request_holds_the_passage_and_earlier_notes_and_nothing_else() -> None:
    assert set(StoryNotesRequest.model_fields) == {
        "language",
        "passage",
        "earlier",
        "absent_before",
    }


@pytest.mark.parametrize(
    ("passage", "earlier"),
    [
        ([], []),
        ([""], []),
        (["a part"] * 121, []),
        (["a part"], [NOTES] * 301),
        (
            ["a part"],
            [StoryNotes(events=[EVENT] * 100, characters=[], open_questions=[])] * 4,
        ),
    ],
    ids=["no part", "an empty part", "too many parts", "too many sessions", "too many notes"],
)
def test_a_request_is_bounded(passage: list[str], earlier: list[StoryNotes]) -> None:
    with pytest.raises(ValidationError):
        _ = request(passage, earlier)


def test_a_request_within_its_bounds_is_accepted() -> None:
    assert request(["one", "two"], [NOTES] * 300).language == "nl"


def test_an_answer_is_bounded() -> None:
    with pytest.raises(ValidationError):
        _ = StoryNotes(events=[EVENT] * 101, characters=[], open_questions=[])
    with pytest.raises(ValidationError):
        _ = StoryEvent(what="x" * 1001, why="", quote="x")
    with pytest.raises(ValidationError):
        _ = StoryNotesResponse(notes=NOTES, model_id="", instructions_version="story-notes-1")
