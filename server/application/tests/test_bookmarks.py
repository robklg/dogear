"""Bookmarks, and the retelling of the reading session that a bookmark names."""

from dataclasses import replace
from datetime import UTC, date, datetime, timedelta, timezone
from uuid import UUID

import pytest

from dogear_adapters.fakes import (
    MemoryDatabase,
    ScriptedPageReader,
    ScriptedReteller,
)
from dogear_application.assessment import AssessmentUseCases
from dogear_application.bookmarks import BookmarkUseCases, RetellingRejection
from dogear_application.books import BookUseCases
from dogear_application.ports import PasswordHash, ReadPages
from dogear_application.reading import ReadingUseCases
from dogear_domain.accounts import Account, AccountName, BirthDate, Tier
from dogear_domain.books import Book
from dogear_domain.identifiers import AccountId, BookId, ReadingSessionId, ScanId
from dogear_domain.language import Language
from dogear_domain.reading import (
    CharacterNote,
    EventNote,
    NoteContent,
    OpenQuestionNote,
    ReadPage,
    Retelling,
    StoryNote,
    StoryNoteSet,
)
from dogear_domain.rejection import Rejected

READER = AccountId(UUID(int=101))
OTHER_READER = AccountId(UUID(int=102))
START = datetime(2026, 3, 1, 16, 0, tzinfo=UTC)
PHOTO = b"\xff\xd8\xff\xe0 a page"
DUTCH = Language("nl")

EVENT = EventNote(what="The fox sees a crow.", why="It is hungry.", quote="a fox saw")
CHARACTER = CharacterNote(who="The crow", what="It is proud.", quote="the proud crow")
QUESTION = OpenQuestionNote(question="Will it sing?", quote="will it sing")
INVENTED = EventNote(what="A dragon comes.", why="", quote="no such words")


def session_id(nth: int) -> ReadingSessionId:
    return ReadingSessionId(UUID(int=200 + nth))


def noted(nth: int, *contents: NoteContent) -> StoryNoteSet:
    """The notes of reading session `nth`. A note of INVENTED has no quote in the passage."""
    notes = [StoryNote(content, content is not INVENTED, 12) for content in contents]
    return StoryNoteSet(session_id(nth), "a-writer", "story-notes-1", notes)


@pytest.fixture
def reteller() -> ScriptedReteller:
    return ScriptedReteller()


@pytest.fixture
def marks(database: MemoryDatabase, reteller: ScriptedReteller) -> BookmarkUseCases:
    return BookmarkUseCases(database=database, reteller=reteller)


@pytest.fixture
async def book(books: BookUseCases, database: MemoryDatabase) -> BookId:
    added = await books.add(READER, "De vos en de raaf", "nl", 148)
    assert isinstance(added, Book)
    database.link(added.id, OTHER_READER)
    return added.id


async def read(
    reading: ReadingUseCases,
    book: BookId,
    nth: int,
    *numbers: int,
    reader: AccountId = READER,
    hand_in: bool = True,
) -> None:
    """Reading session `nth`, on day `nth`, with a photo of the pages with these numbers."""
    at = START + timedelta(days=nth)
    _ = await reading.start(reader, session_id(nth), book, at)
    _ = await reading.stop(reader, session_id(nth), at + timedelta(minutes=20))
    if numbers:
        page_reader = reading.page_reader
        assert isinstance(page_reader, ScriptedPageReader)
        pages = [
            ReadPage(number=number, text="one two three", framing="whole", legibility="clear")
            for number in numbers
        ]
        page_reader.answer = ReadPages(pages=pages, model="a-model")
        _ = await reading.scan(reader, session_id(nth), ScanId(UUID(int=300 + nth)), PHOTO, at)
    if hand_in:
        _ = await reading.complete_without_summary(reader, session_id(nth), at + timedelta(hours=1))


@pytest.mark.requirement("SES-009")
async def test_a_bookmark_tells_the_page_and_the_words_of_its_reading_session(
    reading: ReadingUseCases, marks: BookmarkUseCases, book: BookId
) -> None:
    await read(reading, book, 1, 11)
    await read(reading, book, 2, 12, 13)
    await read(reading, book, 3, hand_in=False)
    await read(reading, book, 4, reader=OTHER_READER)

    (found,) = await marks.of_reader(READER)

    assert found.session.id == session_id(2)
    assert (found.last_page, found.words_read, found.has_story) == (13, 6, True)


@pytest.mark.requirement("SES-009")
async def test_a_bookmark_without_photos_has_no_page_and_no_story(
    reading: ReadingUseCases, marks: BookmarkUseCases, book: BookId
) -> None:
    await read(reading, book, 1)

    (found,) = await marks.of_reader(READER)

    assert (found.last_page, found.words_read, found.has_story) == (None, None, False)


@pytest.mark.requirement("SES-009")
async def test_a_finished_book_has_no_bookmark(
    reading: ReadingUseCases, marks: BookmarkUseCases, book: BookId
) -> None:
    await read(reading, book, 1, 11)
    assert await reading.finish_book(READER, book, START + timedelta(days=2)) is None

    assert await marks.of_reader(READER) == []


@pytest.mark.requirement("RETELL-001")
async def test_a_retelling_is_written_from_the_quoted_events_and_characters(
    reading: ReadingUseCases,
    marks: BookmarkUseCases,
    reteller: ScriptedReteller,
    database: MemoryDatabase,
    book: BookId,
) -> None:
    await read(reading, book, 1, 11)
    database.state.pending_notes.clear()
    database.state.pending.clear()
    database.state.story_notes[session_id(1)] = noted(1, EVENT, QUESTION, INVENTED, CHARACTER)

    told = await marks.retelling(READER, session_id(1), "en")

    assert isinstance(told, Retelling)
    assert (told.language, told.model, told.instructions) == ("en", "scripted", "scripted-1")
    assert reteller.asked == [(Language("en"), [EVENT, CHARACTER])]


@pytest.mark.requirement("RETELL-001")
async def test_a_retelling_is_stored_once_for_each_language(
    reading: ReadingUseCases,
    marks: BookmarkUseCases,
    reteller: ScriptedReteller,
    database: MemoryDatabase,
    book: BookId,
) -> None:
    await read(reading, book, 1, 11)
    database.state.pending_notes.clear()
    database.state.pending.clear()
    database.state.story_notes[session_id(1)] = noted(1, EVENT)

    first = await marks.retelling(READER, session_id(1), "nl")
    again = await marks.retelling(READER, session_id(1), " NL ")
    english = await marks.retelling(READER, session_id(1), "en")

    assert again == first
    assert english != first
    assert [language for language, _ in reteller.asked] == ["nl", "en"]


@pytest.mark.requirement("RETELL-001")
async def test_an_outage_stores_nothing_and_a_later_request_succeeds(
    reading: ReadingUseCases,
    marks: BookmarkUseCases,
    reteller: ScriptedReteller,
    database: MemoryDatabase,
    book: BookId,
) -> None:
    await read(reading, book, 1, 11)
    database.state.pending_notes.clear()
    database.state.pending.clear()
    database.state.story_notes[session_id(1)] = noted(1, EVENT)
    reteller.answers = [Rejected("retelling_unavailable")]

    assert await marks.retelling(READER, session_id(1), "nl") == Rejected("retelling_unavailable")
    assert isinstance(await marks.retelling(READER, session_id(1), "nl"), Retelling)


@pytest.mark.requirement("RETELL-001")
async def test_a_bookmark_has_a_story_only_where_there_is_something_to_retell(
    reading: ReadingUseCases,
    marks: BookmarkUseCases,
    database: MemoryDatabase,
    book: BookId,
) -> None:
    await read(reading, book, 1, 11)

    [pending] = await marks.of_reader(READER)
    assert pending.has_story
    database.state.pending_notes.clear()
    database.state.pending.clear()
    for contents, expected in (((), False), ((QUESTION, INVENTED), False), ((EVENT,), True)):
        database.state.story_notes[session_id(1)] = noted(1, *contents)
        [found] = await marks.of_reader(READER)
        assert found.has_story is expected


@pytest.mark.requirement("RETELL-001")
async def test_notes_with_nothing_to_retell_ask_no_model(
    reading: ReadingUseCases,
    marks: BookmarkUseCases,
    reteller: ScriptedReteller,
    database: MemoryDatabase,
    book: BookId,
) -> None:
    await read(reading, book, 1, 11)
    database.state.pending_notes.clear()
    database.state.pending.clear()

    for contents in ((), (QUESTION,), (INVENTED,)):
        database.state.story_notes[session_id(1)] = noted(1, *contents)
        assert await marks.retelling(READER, session_id(1), "nl") is None
    assert reteller.asked == []


@pytest.mark.requirement("RETELL-001", "SES-004")
async def test_a_retelling_is_refused(
    reading: ReadingUseCases,
    marks: BookmarkUseCases,
    reteller: ScriptedReteller,
    book: BookId,
) -> None:
    await read(reading, book, 1, 11)
    await read(reading, book, 2, hand_in=False)
    refused = [
        (OTHER_READER, 1, "nl", "reading_session_unknown"),
        (READER, 9, "nl", "reading_session_unknown"),
        (READER, 2, "nl", "reading_session_not_completed"),
        (READER, 1, "xx", "language_malformed"),
    ]

    for asker, nth, language, code in refused:
        assert await marks.retelling(asker, session_id(nth), language) == Rejected(code)
    assert reteller.asked == []


@pytest.mark.requirement("RETELL-002")
async def test_a_retelling_is_awaited_while_the_notes_are_pending(
    reading: ReadingUseCases,
    marks: BookmarkUseCases,
    reteller: ScriptedReteller,
    database: MemoryDatabase,
    book: BookId,
) -> None:
    await read(reading, book, 1, 11)
    assert await marks.retelling(READER, session_id(1), "nl") is None

    database.state.story_notes[session_id(1)] = noted(1, EVENT)

    assert await marks.retelling(READER, session_id(1), "nl") is None
    assert reteller.asked == []


@pytest.mark.requirement("RETELL-002")
async def test_a_photo_that_arrives_while_the_retelling_is_written_stores_nothing(
    reading: ReadingUseCases,
    marks: BookmarkUseCases,
    reteller: ScriptedReteller,
    database: MemoryDatabase,
    book: BookId,
) -> None:
    await read(reading, book, 1, 11)
    database.state.pending_notes.clear()
    database.state.pending.clear()
    database.state.story_notes[session_id(1)] = noted(1, EVENT)

    async def photo_arrives() -> None:
        assert database.open_units == 0
        async with database.begin() as work:
            await work.story_notes.mark(session_id(1), UUID(int=1), START)

    reteller.observe = photo_arrives

    assert await marks.retelling(READER, session_id(1), "nl") is None
    assert database.state.retellings == {}


@pytest.mark.requirement("RETELL-002")
async def test_the_first_of_two_retellings_that_are_written_at_once_counts(
    reading: ReadingUseCases,
    marks: BookmarkUseCases,
    reteller: ScriptedReteller,
    database: MemoryDatabase,
    book: BookId,
) -> None:
    await read(reading, book, 1, 11)
    database.state.pending_notes.clear()
    database.state.pending.clear()
    database.state.story_notes[session_id(1)] = noted(1, EVENT)
    first = Retelling(DUTCH, "The first one.", "a-model", "retelling-1")

    async def another_stores_first() -> None:
        async with database.begin() as work:
            await work.retellings.add(session_id(1), first)

    reteller.observe = another_stores_first

    assert await marks.retelling(READER, session_id(1), "nl") == first


@pytest.mark.requirement("RETELL-004")
async def test_a_retelling_waits_while_questions_can_still_come(
    reading: ReadingUseCases,
    marks: BookmarkUseCases,
    database: MemoryDatabase,
    book: BookId,
) -> None:
    await read(reading, book, 1, 11)
    database.state.pending_notes.clear()
    database.state.story_notes[session_id(1)] = noted(1, EVENT)

    told = await marks.retelling(READER, session_id(1), "nl")
    (bookmark,) = await marks.of_reader(READER)

    assert told is None
    assert bookmark.quiz.awaited is True


@pytest.mark.requirement("RETELL-004")
async def test_a_retelling_waits_until_every_question_is_answered(
    reading: ReadingUseCases,
    marks: BookmarkUseCases,
    assessment: AssessmentUseCases,
    database: MemoryDatabase,
    book: BookId,
) -> None:
    await read(reading, book, 1, 11)
    database.state.pending_notes.clear()
    database.state.story_notes[session_id(1)] = noted(1, EVENT)
    assert await reading.pages_complete(READER, session_id(1), "nl") is None
    _ = await assessment.assess_next()
    (bookmark,) = await marks.of_reader(READER)
    assert bookmark.quiz.is_open

    open_still: list[Retelling | Rejected[RetellingRejection] | None] = []
    for state in bookmark.quiz.questions:
        open_still.append(await marks.retelling(READER, session_id(1), "nl"))
        _ = await reading.answer(READER, session_id(1), state.question.id, 0)
    told = await marks.retelling(READER, session_id(1), "nl")

    assert open_still == [None, None, None]
    assert told is not None


@pytest.mark.requirement("RETELL-004")
async def test_a_retelling_waits_for_an_open_inferential_question(
    reading: ReadingUseCases,
    marks: BookmarkUseCases,
    assessment: AssessmentUseCases,
    database: MemoryDatabase,
    book: BookId,
) -> None:
    await read(reading, book, 1, 11)
    started = database.state.sessions[session_id(1)]
    database.state.sessions[session_id(1)] = replace(started, goals=("comprehension",))
    database.state.pending_notes.clear()
    database.state.story_notes[session_id(1)] = noted(1, EVENT)
    assert await reading.pages_complete(READER, session_id(1), "nl") is None
    _ = await assessment.assess_next()
    (bookmark,) = await marks.of_reader(READER)
    basic = [state for state in bookmark.quiz.questions if state.question.kind == "basic"]
    for state in basic:
        _ = await reading.answer(READER, session_id(1), state.question.id, 0)

    told = await marks.retelling(READER, session_id(1), "nl")
    (after,) = await marks.of_reader(READER)

    assert (len(basic), told) == (3, None)
    assert after.quiz.is_open


async def set_tier(database: MemoryDatabase, born: date | None, given: Tier | None = None) -> None:
    async with database.begin() as work:
        birth_date = None if born is None else BirthDate(born)
        await work.accounts.set_tier(READER, birth_date, given)


def to_retell(database: MemoryDatabase) -> None:
    """Reading session 1 has notes, and no question is to come."""
    database.state.pending_notes.clear()
    database.state.pending.clear()
    database.state.story_notes[session_id(1)] = noted(1, EVENT)


@pytest.fixture
async def retellable(
    reading: ReadingUseCases, database: MemoryDatabase, book: BookId
) -> MemoryDatabase:
    """A database in which the retelling of reading session 1 can be written."""
    await read(reading, book, 1, 11)
    to_retell(database)
    return database


# Reading session 1 stops on 2026-03-02.
@pytest.mark.requirement("RETELL-005")
@pytest.mark.parametrize(
    ("born_and_given", "ages"),
    [
        ((date(2020, 1, 1), None), (0, 8)),
        ((date(2016, 1, 1), None), (9, 11)),
        ((date(2010, 1, 1), None), (12, None)),
        ((None, None), (12, None)),
        ((date(2020, 1, 1), "explorer"), (9, 11)),
        ((date(2010, 1, 1), "starter"), (0, 8)),
        ((date(2017, 3, 2), None), (9, 11)),
        ((date(2017, 3, 3), None), (0, 8)),
    ],
    ids=[
        "starter",
        "explorer",
        "navigator",
        "no birth date",
        "a given tier above that of the age",
        "a given tier below that of the age",
        "a birthday on the day of the stop",
        "a birthday after the stop",
    ],
)
async def test_a_retelling_is_asked_for_the_ages_of_the_tier(
    retellable: MemoryDatabase,
    marks: BookmarkUseCases,
    reteller: ScriptedReteller,
    born_and_given: tuple[date | None, Tier | None],
    ages: tuple[int, int | None],
) -> None:
    await set_tier(retellable, *born_and_given)

    _ = await marks.retelling(READER, session_id(1), "nl")

    assert reteller.ages == [ages]


@pytest.mark.requirement("RETELL-005")
async def test_a_retelling_for_a_parent_is_asked_for_the_highest_tier(
    reading: ReadingUseCases,
    marks: BookmarkUseCases,
    reteller: ScriptedReteller,
    database: MemoryDatabase,
    book: BookId,
) -> None:
    parent = AccountId(UUID(int=103))
    async with database.begin() as work:
        account = Account(id=parent, name=AccountName("Parent"), role="parent")
        _ = await work.accounts.add(account, PasswordHash("a hash"))
    database.link(book, parent)
    await read(reading, book, 1, 11, reader=parent)
    to_retell(database)

    _ = await marks.retelling(parent, session_id(1), "nl")

    assert reteller.ages == [(12, None)]


@pytest.mark.requirement("RETELL-005")
async def test_a_tier_that_a_parent_gives_after_the_stop_counts(
    reading: ReadingUseCases,
    marks: BookmarkUseCases,
    reteller: ScriptedReteller,
    database: MemoryDatabase,
    book: BookId,
) -> None:
    await set_tier(database, date(2020, 1, 1))
    await read(reading, book, 1, 11)
    to_retell(database)
    await set_tier(database, date(2020, 1, 1), "navigator")

    _ = await marks.retelling(READER, session_id(1), "nl")

    assert reteller.ages == [(12, None)]


@pytest.mark.requirement("RETELL-005")
async def test_the_day_of_the_age_is_that_of_utc(
    reading: ReadingUseCases,
    marks: BookmarkUseCases,
    reteller: ScriptedReteller,
    database: MemoryDatabase,
    book: BookId,
) -> None:
    # The birthday that changes the tier. In UTC the stop is on the day before.
    await set_tier(database, date(2017, 3, 2))
    stopped = datetime(2026, 3, 2, 0, 10, tzinfo=timezone(timedelta(hours=2)))
    _ = await reading.start(READER, session_id(1), book, stopped - timedelta(minutes=20))
    _ = await reading.stop(READER, session_id(1), stopped)
    _ = await reading.complete_without_summary(READER, session_id(1), stopped)
    to_retell(database)

    _ = await marks.retelling(READER, session_id(1), "nl")

    assert reteller.ages == [(0, 8)]


@pytest.mark.requirement("RETELL-001", "RETELL-005")
async def test_a_stored_retelling_stays_when_the_tier_changes(
    reading: ReadingUseCases,
    marks: BookmarkUseCases,
    reteller: ScriptedReteller,
    database: MemoryDatabase,
    book: BookId,
) -> None:
    await read(reading, book, 1, 11)
    to_retell(database)
    first = await marks.retelling(READER, session_id(1), "nl")
    await set_tier(database, date(2020, 1, 1))

    again = await marks.retelling(READER, session_id(1), "nl")

    assert again == first
    assert len(reteller.asked) == 1
