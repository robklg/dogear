"""Story notes: when they are written, from what, and what is stored."""

from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest

from dogear_adapters.fakes import (
    FixedClock,
    MemoryDatabase,
    ScriptedPageReader,
    ScriptedStoryNoteWriter,
)
from dogear_application.books import BookUseCases
from dogear_application.passages import NOTES_BEFORE, nearest
from dogear_application.ports import ReadPages, WrittenNotes
from dogear_application.reading import ReadingUseCases, Retake
from dogear_application.story_notes import (
    Postponed,
    Removed,
    Stale,
    StoryNoteUseCases,
    Written,
)
from dogear_domain.books import Book
from dogear_domain.identifiers import AccountId, BookId, ReadingSessionId, ScanId
from dogear_domain.reading import EventNote, ReadPage, Scan, StoryNoteSet
from dogear_domain.rejection import Rejected

READER = AccountId(UUID(int=101))
OTHER_READER = AccountId(UUID(int=102))
START = datetime(2026, 3, 1, 16, 0, tzinfo=UTC)
PHOTO = b"\xff\xd8\xff\xe0 a page"
WAIT = timedelta(seconds=5)
LONG = timedelta(hours=2)


def session_id(nth: int) -> ReadingSessionId:
    return ReadingSessionId(UUID(int=200 + nth))


def scan_id(nth: int) -> ScanId:
    return ScanId(UUID(int=300 + nth))


def words(number: int) -> str:
    return f"On page {number} the fox finds a thing called number{number} in the wood."


def note(quote: str, what: str = "") -> EventNote:
    return EventNote(what=what or f"noted {quote}", why="", quote=quote)


def answered(*contents: EventNote) -> WrittenNotes:
    return WrittenNotes(notes=list(contents), model="a-writer", instructions="story-notes-1")


@pytest.fixture
def writer() -> ScriptedStoryNoteWriter:
    return ScriptedStoryNoteWriter()


@pytest.fixture
def story_notes(
    database: MemoryDatabase,
    clock: FixedClock,
    writer: ScriptedStoryNoteWriter,
) -> StoryNoteUseCases:
    return StoryNoteUseCases(database=database, writer=writer, clock=clock)


@pytest.fixture
async def book(books: BookUseCases, database: MemoryDatabase) -> BookId:
    added = await books.add(READER, "De vos en de raaf", "nl", 148)
    assert isinstance(added, Book)
    database.link(added.id, OTHER_READER)
    return added.id


class Reader:
    """Reads a book in one reading session after another."""

    def __init__(self, reading: ReadingUseCases, book: BookId) -> None:
        self.reading: ReadingUseCases = reading
        # The fakes of the reading use cases, so that a test reads and scripts them.
        page_reader, database = reading.page_reader, reading.database
        assert isinstance(page_reader, ScriptedPageReader)
        assert isinstance(database, MemoryDatabase)
        self.page_reader: ScriptedPageReader = page_reader
        self.database: MemoryDatabase = database
        self.book: BookId = book

    async def stops(
        self, nth: int, *, reader: AccountId = READER, book: BookId | None = None
    ) -> None:
        at = START + timedelta(days=nth)
        _ = await self.reading.start(reader, session_id(nth), book or self.book, at)
        _ = await self.reading.stop(reader, session_id(nth), at + timedelta(minutes=20))

    async def photographs(
        self,
        nth: int,
        scan: int,
        *numbers: int,
        reader: AccountId = READER,
        legibility: str = "clear",
    ) -> Scan:
        pages = [
            ReadPage(
                number=number,
                text=words(number),
                framing="whole",
                legibility="poor" if legibility == "poor" else "clear",
            )
            for number in numbers
        ]
        self.page_reader.answer = ReadPages(pages=pages, model="a-model")
        stored = await self.reading.scan(
            reader, session_id(nth), scan_id(scan), PHOTO, START + timedelta(days=nth, seconds=scan)
        )
        assert isinstance(stored, Scan)
        return stored

    async def hands_in(self, nth: int, *, reader: AccountId = READER) -> None:
        summary = await self.reading.submit_summary(
            reader, session_id(nth), "A secret summary.", START + timedelta(days=nth, hours=1)
        )
        assert not isinstance(summary, Rejected)


@pytest.fixture
def reader(reading: ReadingUseCases, book: BookId) -> Reader:
    return Reader(reading, book)


async def write(
    story_notes: StoryNoteUseCases, clock: FixedClock, after: timedelta = WAIT
) -> object:
    clock.advance(after)
    return await story_notes.write_next()


async def write_all(story_notes: StoryNoteUseCases, clock: FixedClock) -> None:
    clock.advance(WAIT)
    while await story_notes.write_next() is not None:
        pass


def stored(database: MemoryDatabase, nth: int) -> StoryNoteSet | None:
    return database.state.story_notes.get(session_id(nth))


@pytest.mark.requirement("FOLLOW-001")
async def test_the_notes_are_written_five_seconds_after_the_photo(
    reader: Reader,
    story_notes: StoryNoteUseCases,
    writer: ScriptedStoryNoteWriter,
    clock: FixedClock,
    database: MemoryDatabase,
) -> None:
    await reader.stops(1)
    _ = await reader.photographs(1, 1, 12)
    writer.answers = [answered(note("the fox finds"))]

    assert await write(story_notes, clock, WAIT - timedelta(seconds=1)) is None
    assert await write(story_notes, clock, timedelta(seconds=1)) == Written(session_id(1))

    (request,) = writer.asked
    assert (request.language, request.parts, request.earlier) == ("nl", [words(12)], [])
    held = stored(database, 1)
    assert held is not None
    assert (held.model, held.instructions) == ("a-writer", "story-notes-1")
    assert [(each.content.quote, each.quoted, each.page) for each in held.notes] == [
        ("the fox finds", True, 12)
    ]
    assert await write(story_notes, clock, LONG) is None


@pytest.mark.requirement("FOLLOW-001")
async def test_a_second_photo_starts_the_wait_again(
    reader: Reader,
    story_notes: StoryNoteUseCases,
    writer: ScriptedStoryNoteWriter,
    clock: FixedClock,
) -> None:
    await reader.stops(1)
    _ = await reader.photographs(1, 1, 13)
    clock.advance(timedelta(seconds=4))
    _ = await reader.photographs(1, 2, 12)

    assert await write(story_notes, clock, timedelta(seconds=4)) is None
    assert await write(story_notes, clock, timedelta(seconds=1)) == Written(session_id(1))
    assert writer.asked[0].parts == [f"{words(12)}\n{words(13)}"]


@pytest.mark.requirement("FOLLOW-001")
async def test_a_repeated_photo_marks_nothing_and_a_late_one_does(
    reader: Reader,
    story_notes: StoryNoteUseCases,
    writer: ScriptedStoryNoteWriter,
    clock: FixedClock,
) -> None:
    await reader.stops(1)
    _ = await reader.photographs(1, 1, 12)
    await write_all(story_notes, clock)
    _ = await reader.photographs(1, 1, 12)

    assert await write(story_notes, clock, LONG) is None

    await reader.hands_in(1)
    _ = await reader.photographs(1, 2, 13)

    assert await write(story_notes, clock) == Written(session_id(1))
    assert writer.asked[-1].parts == [f"{words(12)}\n{words(13)}"]


@pytest.mark.requirement("FOLLOW-001")
async def test_removing_a_photo_writes_the_notes_again(
    reader: Reader,
    reading: ReadingUseCases,
    story_notes: StoryNoteUseCases,
    writer: ScriptedStoryNoteWriter,
    clock: FixedClock,
) -> None:
    await reader.stops(1)
    _ = await reader.photographs(1, 1, 12)
    _ = await reader.photographs(1, 2, 13)
    await write_all(story_notes, clock)

    _ = await reading.remove_scan(READER, session_id(1), scan_id(2))

    assert await write(story_notes, clock) == Written(session_id(1))
    assert writer.asked[-1].parts == [words(12)]

    # A photo that is removed already, and one that was never stored, change nothing.
    _ = await reading.remove_scan(READER, session_id(1), scan_id(2))
    _ = await reading.remove_scan(READER, session_id(1), scan_id(9))

    assert await write(story_notes, clock, LONG) is None


@pytest.mark.requirement("FOLLOW-001")
async def test_a_retake_writes_the_notes_again(
    reader: Reader,
    reading: ReadingUseCases,
    story_notes: StoryNoteUseCases,
    page_reader: ScriptedPageReader,
    clock: FixedClock,
) -> None:
    await reader.stops(1)
    _ = await reader.photographs(1, 1, 12)
    await write_all(story_notes, clock)
    page_reader.answer = ReadPages(
        pages=[ReadPage(number=12, text="Better words.", framing="whole", legibility="clear")],
        model="a-model",
    )

    _ = await reading.scan(READER, session_id(1), Retake(scan_id(2), scan_id(1)), PHOTO, START)

    assert await write(story_notes, clock) == Written(session_id(1))


@pytest.mark.requirement("FOLLOW-002")
async def test_the_notes_of_earlier_reading_sessions_are_passed_and_no_summary(
    reader: Reader,
    books: BookUseCases,
    story_notes: StoryNoteUseCases,
    writer: ScriptedStoryNoteWriter,
    clock: FixedClock,
) -> None:
    other = await books.add(READER, "Another book", "en", 90)
    assert isinstance(other, Book)
    # Another reader, another book, an unfinished reading session and a later part of the book.
    await reader.stops(1, reader=OTHER_READER)
    _ = await reader.photographs(1, 1, 1, reader=OTHER_READER)
    await reader.hands_in(1, reader=OTHER_READER)
    await reader.stops(2, book=other.id)
    _ = await reader.photographs(2, 2, 2)
    await reader.hands_in(2)
    await reader.stops(3)
    _ = await reader.photographs(3, 3, 3)
    await reader.stops(4)
    _ = await reader.photographs(4, 4, 90)
    await reader.hands_in(4)
    await reader.stops(5)
    _ = await reader.photographs(5, 5, 10)
    await reader.hands_in(5)
    for number in (1, 2, 3, 90, 10):
        writer.answers.append(answered(note(f"called number{number} in")))
    await write_all(story_notes, clock)

    await reader.stops(6)
    _ = await reader.photographs(6, 6, 11)
    writer.asked.clear()
    await write_all(story_notes, clock)

    (request,) = writer.asked
    assert request.earlier == [[note("called number10 in")]]
    assert not request.absent_before
    assert "secret" not in str(request)


@pytest.mark.requirement("FOLLOW-002")
@pytest.mark.requirement("FOLLOW-008")
async def test_nothing_of_before_the_book_was_finished_is_passed(
    reader: Reader,
    reading: ReadingUseCases,
    story_notes: StoryNoteUseCases,
    writer: ScriptedStoryNoteWriter,
    clock: FixedClock,
) -> None:
    await reader.stops(1)
    _ = await reader.photographs(1, 1, 10)
    await reader.hands_in(1)
    writer.answers = [answered(note("called number10 in"))]
    await write_all(story_notes, clock)
    _ = await reading.finish_book(READER, reader.book, START + timedelta(days=1, hours=2))
    await reader.stops(2)
    _ = await reader.photographs(2, 2, 11)

    await write_all(story_notes, clock)

    assert writer.asked[-1].earlier == []


@pytest.mark.requirement("FOLLOW-007")
async def test_the_writer_is_told_where_pages_are_absent(
    reader: Reader,
    story_notes: StoryNoteUseCases,
    writer: ScriptedStoryNoteWriter,
    clock: FixedClock,
) -> None:
    await reader.stops(1)
    _ = await reader.photographs(1, 1, 10)
    await reader.hands_in(1)
    await write_all(story_notes, clock)
    await reader.stops(2)
    _ = await reader.photographs(2, 2, 14)
    _ = await reader.photographs(2, 3, 16)

    await write_all(story_notes, clock)

    request = writer.asked[-1]
    assert request.parts == [words(14), words(16)]
    assert request.absent_before


@pytest.mark.requirement("FOLLOW-002")
async def test_a_note_of_a_page_that_is_read_again_is_left_out(
    reader: Reader,
    story_notes: StoryNoteUseCases,
    writer: ScriptedStoryNoteWriter,
    clock: FixedClock,
) -> None:
    await reader.stops(1)
    _ = await reader.photographs(1, 1, 10, 11)
    await reader.hands_in(1)
    writer.answers = [
        answered(note("called number10 in"), note("called number11 in"), note("not in the text"))
    ]
    await write_all(story_notes, clock)
    await reader.stops(2)
    _ = await reader.photographs(2, 2, 11, 12)

    await write_all(story_notes, clock)

    assert writer.asked[-1].earlier == [[note("called number10 in")]]


@pytest.mark.requirement("FOLLOW-002")
async def test_the_nearest_notes_are_kept(
    reader: Reader,
    story_notes: StoryNoteUseCases,
    writer: ScriptedStoryNoteWriter,
    clock: FixedClock,
) -> None:
    half = NOTES_BEFORE // 2
    for nth, page in ((1, 1), (2, 2), (3, 3)):
        await reader.stops(nth)
        _ = await reader.photographs(nth, nth, page)
        await reader.hands_in(nth)
        writer.answers.append(
            answered(
                *(note(f"called number{page} in", f"{page}-{index}") for index in range(half + 1))
            )
        )
        await write_all(story_notes, clock)
    await reader.stops(4)
    _ = await reader.photographs(4, 4, 4)

    await write_all(story_notes, clock)

    earlier = writer.asked[-1].earlier
    assert [len(notes) for notes in earlier] == [half - 1, half + 1]
    assert sum(len(notes) for notes in earlier) == NOTES_BEFORE
    assert [notes[0].quote for notes in earlier] == ["called number2 in", "called number3 in"]


@pytest.mark.requirement("FOLLOW-002")
def test_the_bound_keeps_the_events_of_a_reading_session_that_fits_in_part() -> None:
    events = [note("called", f"event-{index}") for index in range(NOTES_BEFORE)]
    last = [note("called", "question")]

    assert nearest([events, last]) == [events[:-1], last]


@pytest.mark.requirement("FOLLOW-006")
@pytest.mark.requirement("FOLLOW-011")
async def test_an_answer_with_all_notes_dropped_is_stored_and_tried_again(
    reader: Reader,
    story_notes: StoryNoteUseCases,
    writer: ScriptedStoryNoteWriter,
    clock: FixedClock,
    database: MemoryDatabase,
) -> None:
    await reader.stops(1)
    _ = await reader.photographs(1, 1, 12)
    writer.answers = [answered(note("not in the text"))]

    outcome = await write(story_notes, clock)

    assert outcome == Postponed(session_id(1), "story_notes_unusable", 1)
    held = stored(database, 1)
    assert held is not None
    assert [(each.quoted, each.page) for each in held.notes] == [(False, None)]

    writer.answers = [answered(note("the fox finds"))]
    assert await write(story_notes, clock, LONG) == Written(session_id(1))
    replaced = stored(database, 1)
    assert replaced is not None
    assert [each.quoted for each in replaced.notes] == [True]


@pytest.mark.requirement("FOLLOW-006")
async def test_a_failed_attempt_is_made_again_after_a_wait_that_grows(
    reader: Reader,
    story_notes: StoryNoteUseCases,
    writer: ScriptedStoryNoteWriter,
    clock: FixedClock,
) -> None:
    await reader.stops(1)
    _ = await reader.photographs(1, 1, 12)
    writer.answers = [Rejected("story_note_writer_unavailable")] * 2

    assert await write(story_notes, clock) == Postponed(
        session_id(1), "story_note_writer_unavailable", 1
    )
    assert await write(story_notes, clock, timedelta(seconds=129)) is None
    second = await write(story_notes, clock, timedelta(seconds=1))
    assert second == Postponed(session_id(1), "story_note_writer_unavailable", 2)
    assert isinstance(second, Postponed)
    assert not second.keeps_failing
    assert await write(story_notes, clock, timedelta(seconds=259)) is None
    assert await write(story_notes, clock, timedelta(seconds=1)) == Written(session_id(1))


def test_a_wait_of_an_hour_says_that_it_keeps_failing() -> None:
    assert Postponed(session_id(1), "story_note_writer_unavailable", 7).keeps_failing


@pytest.mark.requirement("FOLLOW-004")
@pytest.mark.parametrize("change", ["added", "removed", "discarded"])
async def test_an_answer_for_old_photos_is_not_stored(
    change: str, reader: Reader, story_notes: StoryNoteUseCases, clock: FixedClock
) -> None:
    writer = story_notes.writer
    assert isinstance(writer, ScriptedStoryNoteWriter)
    reading, database = reader.reading, reader.database
    await reader.stops(1)
    _ = await reader.photographs(1, 1, 12)
    _ = await reader.photographs(1, 2, 13)

    async def meanwhile() -> None:
        writer.observe = None
        match change:
            case "added":
                _ = await reader.photographs(1, 3, 14)
            case "removed":
                _ = await reading.remove_scan(READER, session_id(1), scan_id(2))
            case _:
                _ = await reading.discard(READER, session_id(1))

    writer.observe = meanwhile

    assert await write(story_notes, clock) == Stale(session_id(1))
    assert stored(database, 1) is None
    if change == "discarded":
        assert await write(story_notes, clock, LONG) is None
    else:
        assert await write(story_notes, clock) == Written(session_id(1))
        assert len(writer.asked[-1].parts[0].split("\n")) == (3 if change == "added" else 1)


@pytest.mark.requirement("FOLLOW-005")
async def test_without_a_readable_page_the_notes_are_removed_and_no_model_is_asked(
    reader: Reader, story_notes: StoryNoteUseCases, clock: FixedClock
) -> None:
    writer = story_notes.writer
    assert isinstance(writer, ScriptedStoryNoteWriter)
    reading, database = reader.reading, reader.database
    await reader.stops(1)
    _ = await reader.photographs(1, 1, 12)
    writer.answers = [answered(note("not in the text"))]
    _ = await write(story_notes, clock)
    _ = await reader.photographs(1, 2, 13, legibility="poor")
    _ = await reading.remove_scan(READER, session_id(1), scan_id(1))
    writer.asked.clear()

    assert await write(story_notes, clock) == Removed(session_id(1))
    assert stored(database, 1) is None
    assert writer.asked == []
    assert await write(story_notes, clock, LONG) is None


@pytest.mark.requirement("FOLLOW-011")
async def test_discarding_removes_the_notes(
    reader: Reader, story_notes: StoryNoteUseCases, clock: FixedClock
) -> None:
    writer = story_notes.writer
    assert isinstance(writer, ScriptedStoryNoteWriter)
    reading, database = reader.reading, reader.database
    await reader.stops(1)
    _ = await reader.photographs(1, 1, 12)
    writer.answers = [answered(note("the fox finds"), note("not in the text"))]
    await write_all(story_notes, clock)

    _ = await reading.discard(READER, session_id(1))

    assert stored(database, 1) is None
