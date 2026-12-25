"""Where a reader is in each book, and the retelling of what they read there last.

A retelling is written when it is first asked for, so a question that fails is
asked again by the next request.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal, assert_never

from dogear_application.ports import Database, Reteller, RetellerRejection
from dogear_derived.reading import bookmarks, last_page, read_count
from dogear_domain.identifiers import AccountId, ReadingSessionId
from dogear_domain.language import LanguageRejection, parse_language
from dogear_domain.reading import (
    AwaitingSummary,
    CharacterNote,
    Completed,
    CompletedWithoutSummary,
    EventNote,
    HandedInReadingSession,
    NoteContent,
    Reading,
    ReadingSession,
    Retelling,
    StoryNoteSet,
)
from dogear_domain.rejection import Rejected

type RetellingRejection = (
    LanguageRejection
    | RetellerRejection
    | Literal["reading_session_unknown", "reading_session_not_completed"]
)


@dataclass(frozen=True, slots=True)
class BookmarkView:
    """The reading session where a reader left off in a book, with what is known of it."""

    session: HandedInReadingSession
    last_page: int | None
    words_read: int | None
    # Whether there is something to retell, or story notes are pending.
    has_story: bool


def retold(notes: StoryNoteSet) -> Sequence[NoteContent]:
    """What a retelling is written from: the events and characters that the passage holds."""
    return [
        note.content
        for note in notes.notes
        if note.quoted and isinstance(note.content, EventNote | CharacterNote)
    ]


def handed_in(
    session: ReadingSession | None, reader: AccountId
) -> Rejected[RetellingRejection] | None:
    """Why this reader gets no retelling of the session, or None where they may."""
    # A session of another account gets the answer of one that does not exist.
    if session is None or session.reader != reader:
        return Rejected("reading_session_unknown")
    match session:
        case Reading() | AwaitingSummary():
            return Rejected("reading_session_not_completed")
        case Completed() | CompletedWithoutSummary():
            return None
        case _:
            assert_never(session)


@dataclass(frozen=True, slots=True)
class BookmarkUseCases:
    database: Database
    reteller: Reteller

    async def of_reader(self, reader: AccountId) -> Sequence[BookmarkView]:
        """The bookmarks of the reader, one for each book that has one."""
        async with self.database.begin() as work:
            found = bookmarks(
                await work.reading_sessions.handed_in(reader),
                await work.pages.all_finishes(reader),
            )
            ids = [session.id for session in found.values()]
            scans = await work.pages.of_sessions(ids)
            retellable = await work.story_notes.retellable(ids)
        views: list[BookmarkView] = []
        for session in found.values():
            own = [scan for scan in scans if scan.session == session.id]
            read = read_count(own, session.id) if any(scan.pages for scan in own) else None
            views.append(
                BookmarkView(
                    session,
                    last_page=last_page(own, session.id),
                    words_read=None if read is None else read.words,
                    has_story=session.id in retellable,
                )
            )
        return views

    async def retelling(
        self, reader: AccountId, session_id: ReadingSessionId, code: str
    ) -> Retelling | Rejected[RetellingRejection] | None:
        """The retelling of a reading session, written now where it is missing.

        None while the notes are pending, and where they hold nothing to retell.
        No unit of work is open while the worker is asked.
        """
        language = parse_language(code)
        if isinstance(language, Rejected):
            return language
        async with self.database.begin() as work:
            refusal = handed_in(await work.reading_sessions.read(session_id), reader)
            if refusal is not None:
                return refusal
            notes = await work.story_notes.settled(session_id)
            stored = await work.retellings.of(session_id, language)
        if not isinstance(notes, StoryNoteSet):
            return None
        material = retold(notes)
        if stored is not None or not material:
            return stored
        answer = await self.reteller.retell(language, material)
        if isinstance(answer, Rejected):
            return answer
        return await self.keep(session_id, notes, answer)

    async def keep(
        self, session_id: ReadingSessionId, notes: StoryNoteSet, answer: Retelling
    ) -> Retelling | None:
        """Store the retelling, unless the notes it was written from changed meanwhile."""
        async with self.database.begin() as work:
            # The hold makes this and the storing of a photo take turns.
            _ = await work.reading_sessions.get(session_id)
            if await work.story_notes.settled(session_id) != notes:
                return None
            await work.retellings.add(session_id, answer)
            return await work.retellings.of(session_id, answer.language)
