"""A story note writer for an instance that does not read pages."""

from typing import override

from dogear_worker.ports import BrokenOutput, NotesWritten, NoteWriter, ProviderUnavailable


class NoNoteWriter(NoteWriter):
    @override
    async def write_notes(
        self, instructions: str, material: str
    ) -> NotesWritten | BrokenOutput | ProviderUnavailable:
        return ProviderUnavailable()
