"""Where a reader is in each book, and the retelling of what they read there last.

A retelling is written when it is first asked for, so a question that fails is
asked again by the next request.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, timedelta
from typing import Literal, assert_never

from dogear_application.ports import Database, Reteller, RetellerRejection, UnitOfWork
from dogear_application.quiz import QuizView, history_of, quiz_of
from dogear_derived.reading import bookmarks, last_page, read_count, timer_time
from dogear_derived.tiers import ages_of, tier_of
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
    quiz: QuizView
    # The full minutes of the timer, where the reading session has several reading intervals.
    timer_minutes: int | None = None


def retold(notes: StoryNoteSet) -> Sequence[NoteContent]:
    """What a retelling is written from: the events and characters that the passage holds."""
    return [
        note.content
        for note in notes.notes
        if note.quoted and isinstance(note.content, EventNote | CharacterNote)
    ]


def handed_in(
    session: ReadingSession | None, reader: AccountId
) -> HandedInReadingSession | Rejected[RetellingRejection]:
    """The session of which this reader may get a retelling, or why they get none."""
    # A session of another account gets the answer of one that does not exist.
    if session is None or session.reader != reader:
        return Rejected("reading_session_unknown")
    match session:
        case Reading() | AwaitingSummary():
            return Rejected("reading_session_not_completed")
        case Completed() | CompletedWithoutSummary():
            return session
        case _:
            assert_never(session)


async def has_question_to_come(work: UnitOfWork, session: ReadingSessionId) -> bool:
    """A retelling tells what a question may ask, so it waits while one is made or unanswered."""
    if await work.assessments.pending_of(session) is not None:
        return True
    assessment = await work.assessments.of_session(session)
    if assessment is None:
        return False
    answered = {answer.question for answer in await work.assessments.answers(session)}
    return any(question.id not in answered for question in assessment.questions)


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
            retellable = await work.story_notes.retellable([each.id for each in found.values()])
            account = await work.accounts.account(reader)
            if account is None:
                raise LookupError(f"account {reader} is not stored")
            history = await history_of(work, account)
            await history.prepare(work, found.values())
            views: list[BookmarkView] = []
            for session in found.values():
                own = history.facts[session.id].scans
                read = read_count(own, session.id) if any(scan.pages for scan in own) else None
                views.append(
                    BookmarkView(
                        session,
                        last_page=last_page(own, session.id),
                        words_read=None if read is None else read.words,
                        has_story=session.id in retellable,
                        quiz=await quiz_of(work, history, session),
                        timer_minutes=(
                            timer_time(session) // timedelta(minutes=1) if session.pauses else None
                        ),
                    )
                )
        return views

    async def retelling(
        self, reader: AccountId, session_id: ReadingSessionId, code: str
    ) -> Retelling | Rejected[RetellingRejection] | None:
        """The retelling of a reading session, written now where it is missing.

        None while the notes are pending, while a question on the session is made or
        waits for its answer, and where the notes hold nothing to retell.
        No unit of work is open while the worker is asked.
        """
        language = parse_language(code)
        if isinstance(language, Rejected):
            return language
        async with self.database.begin() as work:
            account = await work.accounts.account(reader)
            if account is None:
                raise LookupError(f"account {reader} is not stored")
            session = handed_in(await work.reading_sessions.read(session_id), reader)
            if isinstance(session, Rejected):
                return session
            notes = await work.story_notes.settled(session_id)
            stored = await work.retellings.of(session_id, language)
            waits = await has_question_to_come(work, session_id)
        if waits or not isinstance(notes, StoryNoteSet):
            return None
        material = retold(notes)
        if stored is not None or not material:
            return stored
        # By UTC, so the day does not depend on the zone in which the moment is held.
        day = session.stopped_at.astimezone(UTC).date()
        answer = await self.reteller.retell(language, material, ages_of(tier_of(account, day)))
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
