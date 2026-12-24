"""The writing of the story notes of one passage.

The answer of a model is checked against the worker contract. A model that
breaks the format is asked again with the rules that it broke, a bounded
number of times. A log line holds a number, never a text.
"""

import asyncio
from collections.abc import Iterator, Sequence

from pydantic import ValidationError

from dogear_logs.events import get_logger
from dogear_worker.page_reading import broken_rule
from dogear_worker.ports import BrokenOutput, NotesWritten, NoteWriter, ProviderUnavailable
from dogear_worker.story_note_instructions import (
    ABSENT,
    ABSENT_PAGES,
    STORY_NOTES,
    VERSION,
    language_name,
)
from dogear_worker_contract.story_notes import (
    StoryNotes,
    StoryNotesRequest,
    StoryNotesResponse,
)

logger = get_logger(__name__)
ATTEMPTS = 2
# All attempts together. It ends before the time limit of the core server.
TIME_LIMIT_SECONDS = 90.0
BROKEN = " Your answer before this one broke these rules: {rules}. Keep them this time."


def note_lines(notes: StoryNotes) -> Iterator[str]:
    if notes.events:
        yield "Events:"
        yield from (
            f"- {event.what}" + (f" (why: {event.why})" if event.why else "")
            for event in notes.events
        )
    if notes.characters:
        yield "Characters:"
        yield from (f"- {one.who}: {one.what}" for one in notes.characters)
    if notes.open_questions:
        yield "Open questions:"
        yield from (f"- {one.question}" for one in notes.open_questions)


def tagged(tag: str, text: str) -> str:
    return f"<{tag}>\n{text}\n</{tag}>"


def material_of(request: StoryNotesRequest) -> str:
    """The text that the model works on: what happened before, then the passage."""
    before = ["\n".join(note_lines(notes)) for notes in request.earlier]
    sessions = "\n\n".join(
        f"Reading session {number}\n{lines}"
        for number, lines in enumerate(filter(None, before), start=1)
    )
    parts = [""] if request.absent_before else []
    passage = f"\n\n{ABSENT}\n\n".join([*parts, *request.passage]).lstrip("\n")
    material = [tagged("what_happened_before", sessions)] if sessions else []
    return "\n\n".join([*material, tagged("passage", passage)])


def instructions_of(request: StoryNotesRequest) -> str:
    instructions = STORY_NOTES.format(book=language_name(request.language))
    if request.absent_before or len(request.passage) > 1:
        instructions += ABSENT_PAGES
    return instructions


def checked(written: NotesWritten) -> StoryNotesResponse | BrokenOutput:
    try:
        notes = StoryNotes.model_validate(written.notes.model_dump(mode="json"))
        return StoryNotesResponse(
            notes=notes, model_id=written.model_id, instructions_version=VERSION
        )
    except ValidationError as error:
        rules = (
            broken_rule(each["loc"], each["type"], each.get("ctx", {})) for each in error.errors()
        )
        return BrokenOutput(tuple(dict.fromkeys(rules)))


async def write_story_notes(
    writer: NoteWriter, request: StoryNotesRequest, *, time_limit: float = TIME_LIMIT_SECONDS
) -> StoryNotesResponse | ProviderUnavailable:
    try:
        async with asyncio.timeout(time_limit):
            return await attempted(writer, instructions_of(request), material_of(request))
    except TimeoutError:
        logger.warning("story_note_writer_out_of_time")
        return ProviderUnavailable()


async def attempted(
    writer: NoteWriter, instructions: str, material: str
) -> StoryNotesResponse | ProviderUnavailable:
    broken: Sequence[str] = ()
    for attempt in range(1, ATTEMPTS + 1):
        asked = instructions + (BROKEN.format(rules="; ".join(broken)) if broken else "")
        output = await writer.write_notes(asked, material)
        if isinstance(output, ProviderUnavailable):
            return output
        answer = output if isinstance(output, BrokenOutput) else checked(output)
        if isinstance(answer, StoryNotesResponse):
            return answer
        logger.warning("story_note_writer_output_outside_format", attempt=attempt)
        broken = answer.rules
    return ProviderUnavailable()
