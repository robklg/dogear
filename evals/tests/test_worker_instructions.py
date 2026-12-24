"""What the worker asks a model is what the evaluation measured."""

import pytest

from dogear_worker.page_break_instructions import DEFAULT_MODEL, EFFORT, MAX_TOKENS, PAGE_BREAK
from dogear_worker.story_note_instructions import STORY_NOTES, StoryNotes, language_name
from dogear_worker.story_notes import instructions_of, material_of
from dogear_worker_contract import story_notes as contract
from evals.cases import Language
from evals.memory_instructions import for_book, with_earlier, written
from evals.page_breaks import CHECKERS, BreakCase, request_of

PASSAGE = "The crow held a piece of cheese."


@pytest.mark.parametrize("language", ["nl", "en", "fr"])
def test_the_worker_checks_a_page_break_as_the_checker_that_won(language: Language) -> None:
    (winner,) = (checker for checker in CHECKERS if checker.name == "sonnet, low")
    measured = request_of(winner, BreakCase("a place", language, "A fox", "came.", 0))

    assert measured is not None
    assert (measured.model, measured.effort) == (DEFAULT_MODEL, EFFORT)
    assert (measured.max_tokens, measured.instructions) == (
        MAX_TOKENS,
        PAGE_BREAK.format(book=language_name(language)),
    )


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
