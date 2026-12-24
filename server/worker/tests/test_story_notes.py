"""The writing of story notes in the worker, between the contract and a model."""

import asyncio
from collections.abc import Sequence
from typing import override

import pytest

from dogear_logs.lines import JsonLines
from dogear_worker.ports import BrokenOutput, NotesWritten, NoteWriter, ProviderUnavailable
from dogear_worker.story_note_instructions import (
    ABSENT,
    STORY_NOTES,
    VERSION,
    Character,
    Event,
    OpenQuestion,
    StoryNotes,
)
from dogear_worker.story_notes import write_story_notes
from dogear_worker_contract import story_notes as contract

PASSAGE = "The crow held a secret cheese."
EVENT = Event(what="The crow has cheese", why="", quote="held a secret cheese")
ANSWER = NotesWritten(
    StoryNotes(events=(EVENT,), characters=(), open_questions=()), model_id="model-served"
)


class Scripted(NoteWriter):
    def __init__(self, *answers: NotesWritten | BrokenOutput | ProviderUnavailable) -> None:
        self.answers: list[NotesWritten | BrokenOutput | ProviderUnavailable] = list(answers)
        self.asked: list[tuple[str, str]] = []
        self.wait: float = 0.0

    @override
    async def write_notes(
        self, instructions: str, material: str
    ) -> NotesWritten | BrokenOutput | ProviderUnavailable:
        self.asked.append((instructions, material))
        await asyncio.sleep(self.wait)
        return self.answers.pop(0)


def request(
    language: str = "en",
    passage: Sequence[str] = (PASSAGE,),
    earlier: Sequence[contract.StoryNotes] = (),
    *,
    absent_before: bool = False,
) -> contract.StoryNotesRequest:
    return contract.StoryNotesRequest(
        language=language,
        passage=list(passage),
        earlier=list(earlier),
        absent_before=absent_before,
    )


def earlier_notes() -> contract.StoryNotes:
    return contract.StoryNotes(
        events=[
            contract.StoryEvent(what="A fox came", why="it was hungry", quote="a fox"),
            contract.StoryEvent(what="It waited", why="", quote="waited"),
        ],
        characters=[contract.StoryCharacter(who="The fox", what="is sly", quote="sly")],
        open_questions=[contract.StoryQuestion(question="Who wins?", quote="wins")],
    )


@pytest.mark.requirement("FOLLOW-009")
async def test_the_answer_names_the_model_and_the_version_of_the_instructions() -> None:
    answer = await write_story_notes(Scripted(ANSWER), request())

    assert isinstance(answer, contract.StoryNotesResponse)
    assert (answer.model_id, answer.instructions_version) == ("model-served", VERSION)
    assert [event.quote for event in answer.notes.events] == ["held a secret cheese"]


async def test_one_part_is_asked_with_the_instructions_that_were_measured() -> None:
    writer = Scripted(ANSWER)

    _ = await write_story_notes(writer, request(earlier=[earlier_notes()]))

    ((instructions, material),) = writer.asked
    assert instructions == STORY_NOTES.format(book="English")
    assert material == (
        "<what_happened_before>\n"
        "Reading session 1\n"
        "Events:\n- A fox came (why: it was hungry)\n- It waited\n"
        "Characters:\n- The fox: is sly\n"
        "Open questions:\n- Who wins?\n"
        "</what_happened_before>\n\n"
        f"<passage>\n{PASSAGE}\n</passage>"
    )


@pytest.mark.requirement("FOLLOW-007")
@pytest.mark.parametrize(
    ("passage", "absent_before", "expected"),
    [
        (["One.", "Two."], False, f"One.\n\n{ABSENT}\n\nTwo."),
        (["One."], True, f"{ABSENT}\n\nOne."),
    ],
    ids=["between the parts", "before the passage"],
)
async def test_absent_pages_are_marked_and_told(
    passage: list[str], *, absent_before: bool, expected: str
) -> None:
    writer = Scripted(ANSWER)

    _ = await write_story_notes(writer, request(passage=passage, absent_before=absent_before))

    ((instructions, material),) = writer.asked
    assert material == f"<passage>\n{expected}\n</passage>"
    assert instructions.startswith(STORY_NOTES.format(book="English"))
    assert "say nothing about them" in instructions


async def test_another_language_is_named_by_its_code() -> None:
    writer = Scripted(ANSWER)

    _ = await write_story_notes(writer, request("de"))

    assert "the language with the ISO 639-1 code 'de'" in writer.asked[0][0]


@pytest.mark.requirement("FOLLOW-010")
async def test_a_broken_answer_is_asked_again_with_the_rules_that_it_broke(
    caplog: pytest.LogCaptureFixture,
) -> None:
    empty = NotesWritten(
        StoryNotes(
            events=(),
            characters=(Character(who="", what="secret", quote="q"),),
            open_questions=(OpenQuestion(question="secret?", quote="q"),),
        ),
        model_id="model-served",
    )
    writer = Scripted(empty, ANSWER)

    answer = await write_story_notes(writer, request())

    assert isinstance(answer, contract.StoryNotesResponse)
    assert "characters.who: at least 1 characters" in writer.asked[1][0]
    assert all("secret" not in JsonLines().format(record) for record in caplog.records)


@pytest.mark.requirement("FOLLOW-010")
async def test_an_answer_that_stays_broken_is_unavailable() -> None:
    writer = Scripted(BrokenOutput(("output: max_tokens",)), BrokenOutput(("output: max_tokens",)))

    assert await write_story_notes(writer, request()) == ProviderUnavailable()
    assert len(writer.asked) == 2


async def test_an_outage_is_not_asked_again() -> None:
    writer = Scripted(ProviderUnavailable())

    assert await write_story_notes(writer, request()) == ProviderUnavailable()
    assert len(writer.asked) == 1


@pytest.mark.requirement("FOLLOW-010")
async def test_the_attempts_end_within_their_time_limit() -> None:
    writer = Scripted(ANSWER)
    writer.wait = 5

    assert await write_story_notes(writer, request(), time_limit=0.01) == ProviderUnavailable()
