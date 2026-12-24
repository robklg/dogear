"""The request to write the story notes of a passage, and the worker's response.

The request holds the text of the passage and the notes of what was read
before, and nothing about who read it.
"""

from typing import Annotated, Self

from pydantic import Field, model_validator

from dogear_worker_contract.summary_assessment import Message

STORY_NOTES_PATH = "/story-notes"
NOTE_TEXT_MAX_LENGTH = 1000
NOTES_PER_KIND = 100
EARLIER_NOTES_MAX = 300
# A passage has at most 120 pages, so it has no more parts.
PARTS_MAX = 120
PART_MAX_LENGTH = 1_300_000

type NoteText = Annotated[str, Field(min_length=1, max_length=NOTE_TEXT_MAX_LENGTH)]
# A quote that is empty is no break of the format: the note is dropped.
type Quote = Annotated[str, Field(max_length=NOTE_TEXT_MAX_LENGTH)]


class StoryEvent(Message):
    what: NoteText
    # Empty where the text does not tell it.
    why: Annotated[str, Field(max_length=NOTE_TEXT_MAX_LENGTH)]
    quote: Quote


class StoryCharacter(Message):
    who: NoteText
    what: NoteText
    quote: Quote


class StoryQuestion(Message):
    question: NoteText
    quote: Quote


class StoryNotes(Message):
    """The notes of one reading session."""

    events: Annotated[list[StoryEvent], Field(max_length=NOTES_PER_KIND)]
    characters: Annotated[list[StoryCharacter], Field(max_length=NOTES_PER_KIND)]
    open_questions: Annotated[list[StoryQuestion], Field(max_length=NOTES_PER_KIND)]


class StoryNotesRequest(Message):
    language: Annotated[str, Field(pattern="^[a-z]{2}$")]
    # The text of the passage. Pages are absent between two parts.
    passage: Annotated[
        list[Annotated[str, Field(min_length=1, max_length=PART_MAX_LENGTH)]],
        Field(min_length=1, max_length=PARTS_MAX),
    ]
    # The notes of each reading session before this one, the earliest first.
    earlier: Annotated[list[StoryNotes], Field(max_length=EARLIER_NOTES_MAX)]
    absent_before: bool

    @model_validator(mode="after")
    def bounded(self) -> Self:
        count = sum(
            len(notes.events) + len(notes.characters) + len(notes.open_questions)
            for notes in self.earlier
        )
        if count > EARLIER_NOTES_MAX:
            raise ValueError("more earlier notes than a request holds")
        return self


class StoryNotesResponse(Message):
    notes: StoryNotes
    model_id: Annotated[str, Field(min_length=1)]
    instructions_version: Annotated[str, Field(min_length=1)]
