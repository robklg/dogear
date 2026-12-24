"""Having the story notes of passages written by the assessment worker.

Pending notes are a row in the database, so they survive a restart of the core
server and an outage of the worker.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import timedelta
from typing import Literal

from dogear_application.ports import (
    Clock,
    Database,
    PendingStoryNotes,
    StoryNoteWriter,
    StoryRequest,
    StoryWriterRejection,
    UnitOfWork,
    WrittenNotes,
)
from dogear_application.retries import LONGEST_RETRY_DELAY, retry_delay
from dogear_derived.story import absent_before, earlier_sessions, passage_parts
from dogear_domain.identifiers import ReadingSessionId
from dogear_domain.reading import (
    NoteContent,
    Page,
    StoryNoteSet,
    is_usable,
    not_in_passage,
    place_notes,
)
from dogear_domain.rejection import Rejected

# The longest that the assessment worker may take for one answer.
ATTEMPT_TIME_LIMIT = timedelta(seconds=100)
# An attempt is over before its notes are due again, so no attempt is made twice at once.
FIRST_RETRY_DELAY = ATTEMPT_TIME_LIMIT + timedelta(seconds=30)
# The most earlier notes that one request holds.
NOTES_BEFORE = 300

type Unusable = StoryWriterRejection | Literal["story_notes_unusable"]


@dataclass(frozen=True, slots=True)
class Written:
    session: ReadingSessionId


@dataclass(frozen=True, slots=True)
class Removed:
    """The reading session has no readable page, so it has no notes."""

    session: ReadingSessionId


@dataclass(frozen=True, slots=True)
class Stale:
    """The photos changed while the notes were written, so the answer is not stored."""

    session: ReadingSessionId


@dataclass(frozen=True, slots=True)
class Postponed:
    """The worker gave no usable answer. The notes stay pending."""

    session: ReadingSessionId
    code: Unusable
    # The attempts so far, this one included.
    attempts: int

    @property
    def keeps_failing(self) -> bool:
        """The wait before the next attempt is the longest one: no short outage."""
        return retry_delay(self.attempts - 1, FIRST_RETRY_DELAY) == LONGEST_RETRY_DELAY


type Outcome = Written | Removed | Stale | Postponed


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
    """What the notes of a reading session are written from, or None where it is gone."""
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


@dataclass(frozen=True, slots=True)
class StoryNoteUseCases:
    database: Database
    writer: StoryNoteWriter
    clock: Clock

    async def write_next(self) -> Outcome | None:
        """Handle the pending notes of one reading session that are due. None when none are.

        The attempt is stored before the worker is asked, and no unit of work
        is open during the question. An attempt that ends in a fault, or with
        the process, is thus tried again after its wait.
        """
        pending = await self.take()
        if pending is None:
            return None
        async with self.database.begin() as work:
            found = await material(work, pending.session)
        if found is None:
            return Stale(pending.session)
        if not found.parts:
            return await self.remove(pending)
        answer = await self.writer.write(found.request)
        return await self.record(pending, found.parts, answer)

    async def take(self) -> PendingStoryNotes | None:
        """Count an attempt for notes that are due and make them due after their wait."""
        async with self.database.begin() as work:
            now = self.clock.now()
            pending = await work.story_notes.claim(now)
            if pending is not None:
                until = now + retry_delay(pending.attempts, FIRST_RETRY_DELAY)
                await work.story_notes.postpone(pending, until)
            return pending

    async def remove(self, pending: PendingStoryNotes) -> Removed | Stale:
        async with self.database.begin() as work:
            # The hold makes this and the storing of a photo take turns.
            _ = await work.reading_sessions.get(pending.session)
            removed = await work.story_notes.remove(pending)
        return Removed(pending.session) if removed else Stale(pending.session)

    async def record(
        self,
        pending: PendingStoryNotes,
        parts: Sequence[Sequence[Page]],
        answer: WrittenNotes | Rejected[StoryWriterRejection],
    ) -> Written | Stale | Postponed:
        attempts = pending.attempts + 1
        if isinstance(answer, Rejected):
            return Postponed(pending.session, answer.code, attempts)
        notes = place_notes(answer.notes, parts)
        written = StoryNoteSet(pending.session, answer.model, answer.instructions, notes)
        is_done = is_usable(notes)
        async with self.database.begin() as work:
            _ = await work.reading_sessions.get(pending.session)
            is_stored = await work.story_notes.record(pending, written, is_done=is_done)
        if not is_stored:
            return Stale(pending.session)
        if not is_done:
            return Postponed(pending.session, "story_notes_unusable", attempts)
        return Written(pending.session)
