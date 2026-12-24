"""A story note writer that calls no model.

It serves local runs and tests of the whole app. It writes one note on the page
of the fixed page reader.
"""

from typing import override

from dogear_worker.ports import BrokenOutput, NotesWritten, NoteWriter, ProviderUnavailable
from dogear_worker.story_note_instructions import Event, StoryNotes

FIXED_NOTES = NotesWritten(
    notes=StoryNotes(
        events=(Event(what="An owl wakes first", why="", quote="The first owl woke"),),
        characters=(),
        open_questions=(),
    ),
    model_id="fixed",
)


class FixedNoteWriter(NoteWriter):
    @override
    async def write_notes(
        self, instructions: str, material: str
    ) -> NotesWritten | BrokenOutput | ProviderUnavailable:
        return FIXED_NOTES
