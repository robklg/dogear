"""When the page breaks of a reading session are checked, and what an answer changes."""

from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest

from dogear_adapters.fakes import (
    FixedClock,
    MemoryDatabase,
    ScriptedPageBreakChecker,
    ScriptedPageReader,
    ScriptedStoryNoteWriter,
)
from dogear_application.books import BookUseCases
from dogear_application.ports import CheckedBreak, PageBreakRejection, ReadPages
from dogear_application.reading import ReadingSessionView, ReadingUseCases
from dogear_application.story_notes import StoryNoteUseCases
from dogear_domain.books import Book
from dogear_domain.identifiers import AccountId, ReadingSessionId, ScanId
from dogear_domain.reading import BreakAnswer, PageBreak, ReadPage, Scan
from dogear_domain.rejection import Rejected

READER = AccountId(UUID(int=101))
SESSION = ReadingSessionId(UUID(int=201))
STOP = datetime(2026, 3, 14, 16, 20, tzinfo=UTC)
PHOTO = b"\xff\xd8\xff\xe0 a page"
OUTAGE: Rejected[PageBreakRejection] = Rejected("page_break_checker_unavailable")


def scan_id(nth: int) -> ScanId:
    return ScanId(UUID(int=300 + nth))


def text(nth: int) -> str:
    return f"The text of page {nth}."


def answered(answer: BreakAnswer) -> CheckedBreak:
    return CheckedBreak(answer=answer, model="a-checker", instructions="page-break-1")


@pytest.fixture(autouse=True)
async def stopped(reading: ReadingUseCases, books: BookUseCases) -> None:
    book = await books.add(READER, "De vos en de raaf", "nl", 48)
    assert isinstance(book, Book)
    _ = await reading.start(READER, SESSION, book.id, STOP - timedelta(minutes=20))
    _ = await reading.stop(READER, SESSION, STOP)


class Camera:
    """Photographs pages, each on a photo of its own, in the order in which it is asked."""

    def __init__(self, reading: ReadingUseCases, page_reader: ScriptedPageReader) -> None:
        self.reading: ReadingUseCases = reading
        self.page_reader: ScriptedPageReader = page_reader

    async def take(self, nth: int, number: int | None = None) -> object:
        page = ReadPage(number=number, text=text(nth), framing="whole", legibility="clear")
        self.page_reader.answer = ReadPages(pages=[page], model="a-model")
        at = STOP + timedelta(seconds=nth)
        return await self.reading.scan(READER, SESSION, scan_id(nth), PHOTO, at)

    async def view(self) -> ReadingSessionView:
        view = await self.reading.get(READER, SESSION)
        assert isinstance(view, ReadingSessionView)
        return view

    async def gaps(self) -> list[tuple[int, int]]:
        return [(gap.after, gap.before) for gap in (await self.view()).missing_pages]

    async def places(self) -> list[tuple[ScanId, ScanId]]:
        return [(place.after, place.before) for place in (await self.view()).missing_between]


@pytest.fixture
def camera(reading: ReadingUseCases, page_reader: ScriptedPageReader) -> Camera:
    return Camera(reading, page_reader)


def stored(database: MemoryDatabase) -> list[PageBreak]:
    return list(database.state.page_breaks.get(SESSION, ()))


@pytest.mark.requirement("SCAN-038")
async def test_a_photo_that_opens_a_gap_is_answered_once_the_text_is_checked(
    camera: Camera, page_break_checker: ScriptedPageBreakChecker, database: MemoryDatabase
) -> None:
    page_break_checker.answers[text(1), text(2)] = answered("runs_on")

    _ = await camera.take(1, 12)
    assert page_break_checker.asked == []
    scan = await camera.take(2, 14)

    assert isinstance(scan, Scan)
    assert page_break_checker.asked == [(text(1), text(2))]
    assert [(each.answer, each.model, each.instructions) for each in stored(database)] == [
        ("runs_on", "a-checker", "page-break-1")
    ]
    assert await camera.gaps() == []


@pytest.mark.requirement("SCAN-038")
async def test_an_answer_is_asked_once(
    camera: Camera, page_break_checker: ScriptedPageBreakChecker
) -> None:
    _ = await camera.take(1, 12)
    _ = await camera.take(2, 14)
    _ = await camera.take(2, 14)
    _ = await camera.take(3, 15)

    assert page_break_checker.asked == [(text(1), text(2))]
    assert await camera.gaps() == [(12, 14)]


@pytest.mark.requirement("SCAN-038")
async def test_a_removed_photo_has_the_gap_that_it_leaves_checked(
    camera: Camera, reading: ReadingUseCases, page_break_checker: ScriptedPageBreakChecker
) -> None:
    for nth in (1, 2, 3):
        _ = await camera.take(nth, 11 + nth)
    assert page_break_checker.asked == []

    _ = await reading.remove_scan(READER, SESSION, scan_id(2))
    _ = await reading.remove_scan(READER, SESSION, scan_id(2))

    assert page_break_checker.asked == [(text(1), text(3))]


@pytest.mark.requirement("SCAN-038")
async def test_a_jump_without_numbers_has_the_other_orders_checked_at_once(
    camera: Camera, page_break_checker: ScriptedPageBreakChecker
) -> None:
    page_break_checker.answers[text(1), text(2)] = answered("does_not")
    page_break_checker.answers[text(2), text(1)] = answered("runs_on")

    _ = await camera.take(1)
    _ = await camera.take(2)

    assert page_break_checker.asked == [(text(1), text(2)), (text(2), text(1))]
    assert await camera.places() == []


@pytest.mark.requirement("SCAN-036")
async def test_a_reading_session_names_the_photos_between_which_a_page_is_missing(
    camera: Camera, page_break_checker: ScriptedPageBreakChecker
) -> None:
    page_break_checker.answers[text(1), text(2)] = answered("does_not")

    _ = await camera.take(1)
    _ = await camera.take(2)

    assert await camera.places() == [(scan_id(1), scan_id(2))]


@pytest.mark.requirement("SCAN-039")
async def test_a_check_without_an_answer_leaves_the_photo_and_the_warning(
    camera: Camera, page_break_checker: ScriptedPageBreakChecker, database: MemoryDatabase
) -> None:
    page_break_checker.answers[text(1), text(2)] = OUTAGE

    _ = await camera.take(1, 12)
    scan = await camera.take(2, 14)

    assert isinstance(scan, Scan)
    assert await camera.gaps() == [(12, 14)]
    assert stored(database) == []
    assert len(page_break_checker.asked) == 1

    # The next photo has it asked again.
    page_break_checker.answers[text(1), text(2)] = answered("runs_on")
    _ = await camera.take(3, 15)
    assert await camera.gaps() == []


@pytest.mark.requirement("SCAN-038")
async def test_a_repeated_photo_or_removal_waits_for_what_has_no_answer(
    camera: Camera, reading: ReadingUseCases, page_break_checker: ScriptedPageBreakChecker
) -> None:
    page_break_checker.answers[text(1), text(2)] = OUTAGE
    _ = await camera.take(1, 12)
    _ = await camera.take(2, 14)
    page_break_checker.answers[text(1), text(2)] = answered("runs_on")

    _ = await camera.take(2, 14)
    assert await camera.gaps() == []

    page_break_checker.answers[text(2), text(4)] = OUTAGE
    _ = await camera.take(3, 15)
    _ = await camera.take(4, 16)
    _ = await reading.remove_scan(READER, SESSION, scan_id(3))
    assert await camera.gaps() == [(14, 16)]
    page_break_checker.answers[text(2), text(4)] = answered("runs_on")

    _ = await reading.remove_scan(READER, SESSION, scan_id(3))
    assert await camera.gaps() == []


@pytest.mark.requirement("SCAN-038")
async def test_no_unit_of_work_is_open_while_a_page_break_is_checked(
    camera: Camera, page_break_checker: ScriptedPageBreakChecker, database: MemoryDatabase
) -> None:
    open_units: list[int] = []

    async def observe() -> None:
        open_units.append(database.open_units)

    page_break_checker.observe = observe
    _ = await camera.take(1, 12)
    _ = await camera.take(2, 14)

    assert open_units == [0]


@pytest.mark.requirement("SES-007")
async def test_a_reading_session_that_is_discarded_during_the_check_stores_no_answer(
    camera: Camera,
    reading: ReadingUseCases,
    page_break_checker: ScriptedPageBreakChecker,
    database: MemoryDatabase,
) -> None:
    async def discard() -> None:
        _ = await reading.discard(READER, SESSION)

    page_break_checker.observe = discard
    _ = await camera.take(1, 12)
    _ = await camera.take(2, 14)

    assert database.state.page_breaks == {}
    assert database.state.pending_notes == {}


@pytest.mark.requirement("FOLLOW-001")
async def test_a_new_answer_has_the_story_notes_written_again(
    camera: Camera,
    page_break_checker: ScriptedPageBreakChecker,
    database: MemoryDatabase,
    clock: FixedClock,
) -> None:
    writer = ScriptedStoryNoteWriter()
    notes = StoryNoteUseCases(database=database, writer=writer, clock=clock)
    page_break_checker.answers[text(1), text(2)] = answered("runs_on")

    async def write_meanwhile() -> None:
        clock.advance(timedelta(seconds=5))
        _ = await notes.write_next()

    page_break_checker.observe = write_meanwhile
    _ = await camera.take(1, 12)
    _ = await camera.take(2, 14)
    clock.advance(timedelta(seconds=5))
    _ = await notes.write_next()

    assert [list(request.parts) for request in writer.asked] == [
        [text(1), text(2)],
        [f"{text(1)}\n{text(2)}"],
    ]
