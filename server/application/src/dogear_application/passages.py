"""A passage with what happened before it, as the assessment worker is asked about it."""

from collections.abc import Sequence
from dataclasses import dataclass

from dogear_application.ports import StoryRequest, UnitOfWork
from dogear_derived.story import absent_before, earlier_sessions, passage_parts
from dogear_domain.identifiers import ReadingSessionId
from dogear_domain.reading import NoteContent, Page, is_usable, not_in_passage

# The most earlier notes that one request holds.
NOTES_BEFORE = 300


@dataclass(frozen=True, slots=True)
class Material:
    parts: Sequence[Sequence[Page]]
    request: StoryRequest


def nearest(earlier: Sequence[Sequence[NoteContent]]) -> Sequence[Sequence[NoteContent]]:
    """The notes of the nearest reading sessions, up to the bound, the earliest first."""
    kept: list[Sequence[NoteContent]] = []
    room = NOTES_BEFORE
    for notes in reversed(earlier):
        # From the front, where the events are: they carry the story.
        if notes[:room]:
            kept.append(notes[:room])
            room -= len(kept[-1])
    return kept[::-1]


async def material(work: UnitOfWork, session_id: ReadingSessionId) -> Material | None:
    """The passage of a reading session and the notes before it, or None where it is gone."""
    session = await work.reading_sessions.read(session_id)
    if session is None:
        return None
    book = await work.books.get(session.book)
    if book is None:
        raise LookupError(f"reading session {session_id} names no stored book")
    scans = await work.pages.history(session.reader, session.book)
    finishes = await work.pages.finishes(session.reader, session.book)
    sets = await work.story_notes.of_book(session.reader, session.book)
    # A set that is unusable is one that is tried again: it is no memory yet.
    noted = {each.session: each.notes for each in sets if is_usable(each.notes)}
    parts = passage_parts(scans, session_id, await work.page_breaks.of_session(session_id))
    earlier = earlier_sessions(scans, finishes, session_id) if parts else ()
    before = [
        [note.content for note in not_in_passage(noted.get(each, ()), parts)] for each in earlier
    ]
    request = StoryRequest(
        language=book.language,
        parts=["\n".join(page.text or "" for page in part) for part in parts],
        earlier=nearest(before),
        absent_before=absent_before(scans, session_id, earlier, list(noted)),
    )
    return Material(parts, request)
