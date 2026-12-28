"""The kept photos and raw answers: when they go, and what a maintainer finds with them."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta

from dogear_application import passages
from dogear_application.ports import (
    Clock,
    Database,
    Dictionary,
    Forgotten,
    KeptOfSession,
    KeptPhoto,
    UnitOfWork,
)
from dogear_derived.reading import PagesOfPhoto, pages_of_photos, photos_not_used
from dogear_derived.words import day_of
from dogear_domain.assessment import Answer, Assessment, Explanation
from dogear_domain.books import Book
from dogear_domain.identifiers import ReadingSessionId, ScanId, UnknownWordId
from dogear_domain.reading import (
    NoteContent,
    PageBreak,
    ReadingSession,
    Scan,
    StoryNoteSet,
    word_key,
)
from dogear_domain.words import ANSWER_KEPT, NamedWords


@dataclass(frozen=True, slots=True)
class RetentionPeriod:
    """For how many days an instance keeps photos and raw answers."""

    days: int

    @property
    def length(self) -> timedelta:
        return timedelta(days=self.days)


@dataclass(frozen=True, slots=True)
class Wanted:
    """What a complaint names. A reading session is found where all that is given holds."""

    reader: str | None = None
    # A part of the title.
    book: str | None = None
    day: date | None = None
    # A page number that was read on a photo, or that the app told of a page.
    page: int | None = None
    # A word that the reader did not know, or one with a line under it.
    word: str | None = None
    session: ReadingSessionId | None = None
    photo: ScanId | None = None


@dataclass(frozen=True, slots=True)
class Evidence:
    """One reading session with what is stored of it and what is kept of it."""

    reader: str
    book: Book
    session: ReadingSession
    scans: Sequence[Scan]
    # Which photo gives which page of the passage, and which photos give none.
    photo_pages: Sequence[PagesOfPhoto]
    photos_not_used: Sequence[ScanId]
    page_breaks: Sequence[PageBreak]
    words: NamedWords | None
    explanations: Mapping[UnknownWordId, Explanation]
    assessment: Assessment | None
    answers: Sequence[Answer]
    story_notes: StoryNoteSet | None
    # The notes of the earlier reading sessions, as they stand now.
    earlier_notes: Sequence[Sequence[NoteContent]]
    kept: KeptOfSession


def holds_day(session: ReadingSession, day: date) -> bool:
    """Whether a reading interval of the session is of this day."""
    days = {day_of(session.day, session.started_at)}
    return day in days | {pause.day for pause in session.pauses}


def holds_word(evidence: Evidence, word: str) -> bool:
    named = () if evidence.words is None else tuple(each.text for each in evidence.words.words)
    underlined = tuple(each for scan in evidence.scans for each in scan.underlined)
    near = tuple(
        each.near_match for each in evidence.explanations.values() if each.near_match is not None
    )
    return word_key(word) in {word_key(each) for each in (*named, *near, *underlined)}


def holds_page(evidence: Evidence, number: int) -> bool:
    """Whether a photo was read with this number, or the app told a page by it.

    The two differ where a page prints no number or its number was misread.
    """
    read = (page.number for scan in evidence.scans for page in scan.pages)
    told = (page.number for photo in evidence.photo_pages for page in photo.pages)
    return number in (*read, *told)


def matches(evidence: Evidence, wanted: Wanted) -> bool:
    """Whether all that is given holds. A name and a title match in any case."""
    return (
        (wanted.reader is None or evidence.reader.casefold() == wanted.reader.casefold())
        and (wanted.book is None or wanted.book.casefold() in evidence.book.title.casefold())
        and (wanted.day is None or holds_day(evidence.session, wanted.day))
        and (wanted.page is None or holds_page(evidence, wanted.page))
        and (wanted.word is None or holds_word(evidence, wanted.word))
        and (
            wanted.photo is None or any(each.scan == wanted.photo for each in evidence.kept.photos)
        )
    )


async def evidence_of(work: UnitOfWork, session_id: ReadingSessionId) -> Evidence:
    session = await work.reading_sessions.read(session_id)
    if session is None:
        raise LookupError(f"something is kept of the unknown reading session {session_id}")
    account = await work.accounts.account(session.reader)
    if account is None:
        raise LookupError(f"reading session {session_id} names no stored account")
    book = await work.books.get(session.book)
    if book is None:
        raise LookupError(f"reading session {session_id} names no stored book")
    history = await work.pages.history(session.reader, session.book)
    words = (await work.unknown_words.of_sessions([session_id])).get(session_id)
    named = () if words is None else tuple(word.id for word in words.words)
    notes = await work.story_notes.of_book(session.reader, session.book)
    story = await passages.material(work, session_id)
    return Evidence(
        reader=account.name,
        book=book,
        session=session,
        scans=[scan for scan in history if scan.session == session_id],
        photo_pages=pages_of_photos(history, session_id),
        photos_not_used=photos_not_used(history, session_id),
        page_breaks=await work.page_breaks.of_session(session_id),
        words=words,
        explanations=await work.unknown_words.explanations(named),
        assessment=await work.assessments.of_session(session_id),
        answers=await work.assessments.answers(session_id),
        story_notes=next((each for each in notes if each.session == session_id), None),
        earlier_notes=() if story is None else story.request.earlier,
        kept=await work.kept.of_session(session_id),
    )


@dataclass(frozen=True, slots=True)
class KeptUseCases:
    database: Database
    clock: Clock
    # None: the instance keeps nothing.
    retention: RetentionPeriod | None
    # None: the instance has no dictionary.
    dictionary: Dictionary | None = field(default=None, kw_only=True)

    async def forget(self) -> Forgotten:
        """Delete what is past the retention period, and without one all that was kept.

        The answers of a dictionary that are past their time go too, and without a dictionary
        every one (PRIV-011). The count that is returned is of photos and raw answers.
        """
        async with self.database.begin() as work:
            if self.dictionary is None:
                await work.dictionary_entries.forget_all()
            else:
                await work.dictionary_entries.forget_before(self.clock.now() - ANSWER_KEPT)
        async with self.database.begin() as work:
            if self.retention is None:
                return await work.kept.forget_all()
            return await work.kept.forget_before(self.clock.now() - self.retention.length)

    async def find(self, wanted: Wanted) -> Sequence[Evidence]:
        """The reading sessions of which something is kept and that match, the latest first."""
        async with self.database.begin() as work:
            sessions = await work.kept.sessions()
            if wanted.session is not None:
                sessions = [each for each in sessions if each == wanted.session]
            found = [await evidence_of(work, each) for each in sessions]
        return sorted(
            (each for each in found if matches(each, wanted)),
            key=lambda each: (each.session.started_at, each.session.id),
            reverse=True,
        )

    async def photo(self, scan: ScanId) -> KeptPhoto | None:
        async with self.database.begin() as work:
            return await work.kept.photo(scan)
