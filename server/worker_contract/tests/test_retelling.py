import pytest
from pydantic import ValidationError

from dogear_worker_contract.retelling import RetellingRequest, RetellingResponse
from dogear_worker_contract.story_notes import StoryNotes

NOTES = StoryNotes(events=[], characters=[], open_questions=[])


@pytest.mark.requirement("PRIV-002")
def test_a_request_holds_the_language_and_notes_and_nothing_else() -> None:
    assert set(RetellingRequest.model_fields) == {"language", "notes"}


def test_a_language_is_a_code() -> None:
    with pytest.raises(ValidationError):
        _ = RetellingRequest(language="Dutch", notes=NOTES)


@pytest.mark.parametrize(
    ("text", "model", "version"),
    [("", "m", "v"), ("a" * 1001, "m", "v"), ("a", "", "v"), ("a", "m", "")],
    ids=["no text", "a text too long", "no model", "no version"],
)
def test_an_answer_is_bounded_and_names_its_origin(text: str, model: str, version: str) -> None:
    with pytest.raises(ValidationError):
        _ = RetellingResponse(text=text, model_id=model, instructions_version=version)
