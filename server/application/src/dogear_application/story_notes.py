"""Having the story notes of passages written by the assessment worker.

Pending notes are a row in the database, so they survive a restart of the core
server and an outage of the worker.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import timedelta
from typing import Literal

from dogear_application.passages import material
from dogear_application.ports import (
    Clock,
    Database,
    PendingStoryNotes,
    StoryNoteWriter,
    StoryWriterRejection,
    WrittenNotes,
)
from dogear_application.retries import LONGEST_RETRY_DELAY, retry_delay
from dogear_domain.identifiers import ReadingSessionId
from dogear_domain.reading import Page, StoryNoteSet, is_usable, place_notes
from dogear_domain.rejection import Rejected

# The longest that the assessment worker may take for one answer.
ATTEMPT_TIME_LIMIT = timedelta(seconds=100)
# An attempt is over before its notes are due again, so no attempt is made twice at once.
FIRST_RETRY_DELAY = ATTEMPT_TIME_LIMIT + timedelta(seconds=30)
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
