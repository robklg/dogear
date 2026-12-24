"""What the worker asks a model for story notes is what the evaluation measured."""

from dogear_worker.story_note_instructions import STORY_NOTES, StoryNotes
from dogear_worker.story_notes import instructions_of, material_of
from dogear_worker_contract import story_notes as contract
from evals.memory_instructions import for_book, with_earlier, written

PASSAGE = "The crow held a piece of cheese."


def test_for_a_passage_without_absent_pages_the_worker_asks_as_measured() -> None:
    earlier = contract.StoryNotes(
        events=[contract.StoryEvent(what="A fox came", why="it was hungry", quote="a fox")],
        characters=[contract.StoryCharacter(who="The fox", what="is sly", quote="sly")],
        open_questions=[contract.StoryQuestion(question="Who wins?", quote="wins")],
    )
    measured = StoryNotes.model_validate_json(earlier.model_dump_json())
    request = contract.StoryNotesRequest(
        language="en", passage=[PASSAGE], earlier=[earlier], absent_before=False
    )

    assert instructions_of(request) == for_book(STORY_NOTES, "en")
    assert material_of(request) == with_earlier([written(measured)], ("passage", PASSAGE))
