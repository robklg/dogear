import json

import pytest
from pydantic import ValidationError

from dogear_worker_contract.retelling import RetellingRequest, RetellingResponse
from dogear_worker_contract.story_notes import StoryNotes

NOTES = StoryNotes(events=[], characters=[], open_questions=[])


@pytest.mark.requirement("PRIV-002")
def test_a_request_holds_the_language_the_notes_and_the_ages_of_a_tier_and_nothing_else() -> None:
    assert set(RetellingRequest.model_fields) == {"language", "notes", "youngest", "oldest"}


@pytest.mark.parametrize(("youngest", "oldest"), [(0, 8), (9, 11), (12, None)])
def test_the_ages_of_a_tier_are_accepted(youngest: int, oldest: int | None) -> None:
    request = RetellingRequest(language="nl", notes=NOTES, youngest=youngest, oldest=oldest)

    assert (request.youngest, request.oldest) == (youngest, oldest)


@pytest.mark.parametrize(
    ("youngest", "oldest"),
    [(-1, None), (121, None), (0, 121), (None, 8)],
    ids=["below zero", "too old", "oldest too old", "an oldest age alone"],
)
def test_ages_outside_their_bounds_are_refused(youngest: int | None, oldest: int | None) -> None:
    with pytest.raises(ValidationError):
        _ = RetellingRequest(language="nl", notes=NOTES, youngest=youngest, oldest=oldest)


def test_a_request_without_ages_names_the_language_and_the_notes_alone() -> None:
    request = RetellingRequest(language="nl", notes=NOTES)
    sent = request.model_dump_json()

    assert set(request.model_dump(mode="json")) == {"language", "notes"}
    assert "youngest" not in sent
    assert "oldest" not in sent
    read = RetellingRequest.model_validate_json(sent)
    assert (read.youngest, read.oldest) == (None, None)


def test_the_highest_tier_is_sent_without_an_oldest_age() -> None:
    sent = RetellingRequest(language="nl", notes=NOTES, youngest=12).model_dump(mode="json")

    assert set(sent) == {"language", "notes", "youngest"}
    assert sent["youngest"] == 12


@pytest.mark.requirement("PRIV-002")
def test_a_field_that_names_a_reader_is_refused() -> None:
    sent = RetellingRequest(language="nl", notes=NOTES).model_dump(mode="json")

    with pytest.raises(ValidationError):
        _ = RetellingRequest.model_validate_json(json.dumps(sent | {"reader": "a name"}))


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
