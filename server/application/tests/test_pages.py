from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import override
from uuid import UUID

import pytest

from dogear_adapters.fakes import FixedClock, MemoryDatabase, ScriptedPageReader
from dogear_application.books import BookUseCases
from dogear_application.ports import ReadPages
from dogear_application.reading import ReadingSessionView, ReadingUseCases, Retake
from dogear_derived.reading import PageOfPhoto, PagesOfPhoto, passage
from dogear_domain.books import Book
from dogear_domain.identifiers import AccountId, BookId, ReadingSessionId, ScanId
from dogear_domain.language import Language
from dogear_domain.photo import Photo
from dogear_domain.reading import GivenInterval, Reading, ReadPage, Scan
from dogear_domain.rejection import Rejected

READER = AccountId(UUID(int=101))
OTHER_READER = AccountId(UUID(int=102))
SESSION = ReadingSessionId(UUID(int=201))
NEXT_SESSION = ReadingSessionId(UUID(int=202))
SCAN = ScanId(UUID(int=301))
SECOND_SCAN = ScanId(UUID(int=302))
START = datetime(2026, 3, 14, 16, 0, tzinfo=UTC)
STOP = START + timedelta(minutes=20)
FINISHED = STOP + timedelta(hours=1)
TAKEN = STOP + timedelta(minutes=1)
TAKEN_AFTER = TAKEN + timedelta(seconds=5)
PHOTO = b"\xff\xd8\xff\xe0 two pages"


def one_page(number: int | None, text: str) -> ReadPages:
    page = ReadPage(number=number, text=text, framing="whole", legibility="clear")
    return ReadPages(pages=[page], model="a-model")


TWO_PAGES = ReadPages(
    pages=[
        ReadPage(number=12, text="A fox sees a crow.", framing="whole", legibility="clear"),
        ReadPage(number=13, text="The crow sings.", framing="clipped", legibility="partly"),
    ],
    model="a-model",
)


@pytest.fixture
async def book(books: BookUseCases) -> BookId:
    added = await books.add(READER, "De vos en de raaf", "nl", 48)
    assert isinstance(added, Book)
    return added.id


@pytest.fixture
async def stopped(reading: ReadingUseCases, book: BookId) -> BookId:
    _ = await reading.start(READER, SESSION, book, START)
    _ = await reading.stop(READER, SESSION, STOP)
    return book


async def counts(reading: ReadingUseCases, session: ReadingSessionId) -> tuple[int | None, ...]:
    view = await reading.get(READER, session)
    assert isinstance(view, ReadingSessionView)
    return view.words_read, view.last_page


def texts(database: MemoryDatabase) -> list[str | None]:
    return [page.text for scan in database.state.scans.values() for page in scan.pages]


@pytest.mark.requirement("SCAN-001")
@pytest.mark.usefixtures("stopped")
async def test_the_pages_of_a_photo_are_stored_with_their_words_and_the_model(
    reading: ReadingUseCases,
    page_reader: ScriptedPageReader,
    database: MemoryDatabase,
) -> None:
    page_reader.answer = TWO_PAGES

    scan = await reading.scan(READER, SESSION, SCAN, PHOTO, TAKEN)

    assert isinstance(scan, Scan)
    assert [(page.number, page.words) for page in scan.pages] == [(12, 5), (13, 3)]
    assert [(page.framing, page.legibility) for page in scan.pages] == [
        ("whole", "clear"),
        ("clipped", "partly"),
    ]
    assert scan.model == "a-model"
    assert database.state.scans == {SCAN: scan}
    assert page_reader.read_in == ["nl"]
    assert await counts(reading, SESSION) == (8, 13)


@pytest.mark.usefixtures("stopped")
async def test_a_reading_session_without_a_scan_tells_no_words(reading: ReadingUseCases) -> None:
    assert await counts(reading, SESSION) == (None, None)


@pytest.mark.usefixtures("stopped")
async def test_no_unit_of_work_is_open_while_the_pages_are_read(
    reading: ReadingUseCases,
    page_reader: ScriptedPageReader,
    database: MemoryDatabase,
) -> None:
    page_reader.answer = TWO_PAGES
    open_units: list[int] = []
    page_reader.observe = lambda: open_units.append(database.open_units)

    _ = await reading.scan(READER, SESSION, SCAN, PHOTO, TAKEN)

    assert open_units == [0]


@pytest.mark.requirement("SCAN-001")
@pytest.mark.usefixtures("stopped")
async def test_a_photo_that_gives_no_page_stores_nothing(
    reading: ReadingUseCases, page_reader: ScriptedPageReader, database: MemoryDatabase
) -> None:
    # The page reader is unavailable until a test gives it an answer.
    assert await reading.scan(READER, SESSION, SCAN, PHOTO, TAKEN) == Rejected(
        "page_reading_unavailable"
    )
    page_reader.answer = ReadPages(pages=[], model="a-model")

    assert await reading.scan(READER, SESSION, SCAN, PHOTO, TAKEN) == Rejected(
        "page_not_recognised"
    )
    assert database.state.scans == {}


@pytest.mark.parametrize(
    ("content", "code"),
    [(b"no picture", "page_photo_malformed"), (PHOTO * 200_000, "page_photo_too_large")],
    ids=["no picture", "too large"],
)
@pytest.mark.usefixtures("stopped")
async def test_a_photo_outside_its_bounds_is_not_read(
    reading: ReadingUseCases,
    page_reader: ScriptedPageReader,
    content: bytes,
    code: str,
) -> None:
    assert await reading.scan(READER, SESSION, SCAN, content, TAKEN) == Rejected(code)
    assert page_reader.read_in == []


@pytest.mark.requirement("SCAN-003")
async def test_a_reading_session_that_runs_is_not_read(
    reading: ReadingUseCases, book: BookId, page_reader: ScriptedPageReader
) -> None:
    _ = await reading.start(READER, SESSION, book, START)

    assert await reading.scan(READER, SESSION, SCAN, PHOTO, TAKEN) == Rejected(
        "reading_session_not_stopped"
    )
    assert page_reader.read_in == []


@pytest.mark.requirement("SCAN-003")
async def test_the_photos_of_two_pauses_give_one_passage_also_while_the_timer_runs_again(
    reading: ReadingUseCases,
    book: BookId,
    page_reader: ScriptedPageReader,
    database: MemoryDatabase,
) -> None:
    first = GivenInterval(START, STOP)
    second = GivenInterval(STOP + timedelta(minutes=5), STOP + timedelta(minutes=15))
    third = GivenInterval(STOP + timedelta(minutes=20), None)
    _ = await reading.start(READER, SESSION, book, START)
    _ = await reading.record_timer(READER, SESSION, [first])
    page_reader.answer = one_page(12, "A fox sees a crow.")
    _ = await reading.scan(READER, SESSION, SCAN, PHOTO, TAKEN)
    _ = await reading.record_timer(READER, SESSION, [first, second, third])
    page_reader.answer = one_page(13, "The crow sings.")

    scanned = await reading.scan(
        READER, SESSION, SECOND_SCAN, PHOTO, second.started_at + timedelta(minutes=11)
    )

    assert isinstance(scanned, Scan)
    view = await reading.get(READER, SESSION)
    assert isinstance(view, ReadingSessionView)
    assert isinstance(view.session, Reading)
    async with database.begin() as work:
        history = await work.pages.history(READER, book)
    assert [page.text for page in passage(history, SESSION)] == [
        "A fox sees a crow.",
        "The crow sings.",
    ]


@pytest.mark.requirement("SES-004")
@pytest.mark.usefixtures("stopped")
async def test_the_session_of_another_reader_takes_no_photo(
    reading: ReadingUseCases, page_reader: ScriptedPageReader
) -> None:
    assert await reading.scan(OTHER_READER, SESSION, SCAN, PHOTO, TAKEN) == Rejected(
        "reading_session_unknown"
    )
    assert page_reader.read_in == []


@pytest.mark.requirement("SCAN-009")
async def test_pages_follow_the_order_in_which_their_photos_were_taken(
    reading: ReadingUseCases,
    stopped: BookId,
    page_reader: ScriptedPageReader,
    database: MemoryDatabase,
) -> None:
    # The photo that was taken later is answered first.
    page_reader.answer = one_page(None, "The end.")
    _ = await reading.scan(READER, SESSION, SECOND_SCAN, PHOTO, TAKEN_AFTER)
    page_reader.answer = one_page(None, "Once upon a time.")
    _ = await reading.scan(READER, SESSION, SCAN, PHOTO, TAKEN)

    async with database.begin() as work:
        history = await work.pages.history(READER, stopped)

    assert [page.text for scan in history for page in scan.pages] == [
        "Once upon a time.",
        "The end.",
    ]


@pytest.mark.requirement("SCAN-017")
@pytest.mark.usefixtures("stopped")
async def test_a_reading_session_tells_its_words_and_pages_until_and_after_its_summary(
    reading: ReadingUseCases, page_reader: ScriptedPageReader
) -> None:
    page_reader.answer = TWO_PAGES
    _ = await reading.scan(READER, SESSION, SCAN, PHOTO, TAKEN)
    # The same two pages, photographed again.
    _ = await reading.scan(READER, SESSION, SECOND_SCAN, PHOTO, TAKEN_AFTER)

    awaiting = await reading.get(READER, SESSION)
    completed = await reading.submit_summary(READER, SESSION, "A fox.", FINISHED)

    for view in (awaiting, completed):
        assert isinstance(view, ReadingSessionView)
        assert (view.words_read, view.pages_read) == (8, 2)


@pytest.mark.requirement("SCAN-017")
@pytest.mark.usefixtures("stopped")
async def test_a_reading_session_without_pages_tells_no_count(reading: ReadingUseCases) -> None:
    view = await reading.get(READER, SESSION)

    assert isinstance(view, ReadingSessionView)
    assert (view.words_read, view.pages_read) == (None, None)


@pytest.mark.requirement("SCAN-014")
@pytest.mark.usefixtures("stopped")
async def test_the_photo_of_a_page_that_was_taken_last_counts(
    reading: ReadingUseCases, page_reader: ScriptedPageReader
) -> None:
    page_reader.answer = one_page(12, "The whole of the page.")
    _ = await reading.scan(READER, SESSION, SECOND_SCAN, PHOTO, TAKEN_AFTER)
    page_reader.answer = one_page(12, "Cut off.")
    _ = await reading.scan(READER, SESSION, SCAN, PHOTO, TAKEN)

    assert await counts(reading, SESSION) == (5, 12)


@pytest.mark.requirement("SCAN-004")
@pytest.mark.usefixtures("stopped")
async def test_a_repeated_photo_is_not_read_again(
    reading: ReadingUseCases, page_reader: ScriptedPageReader
) -> None:
    page_reader.answer = TWO_PAGES
    first = await reading.scan(READER, SESSION, SCAN, PHOTO, TAKEN)

    repeated = await reading.scan(READER, SESSION, SCAN, PHOTO, TAKEN)

    assert repeated == first
    assert page_reader.read_in == ["nl"]


TURNED_PAGE = ReadPages(
    pages=[
        ReadPage(
            number=12,
            text="A fox sees a crow.",
            framing="whole",
            legibility="clear",
            orientation="left",
        )
    ],
    model="a-model",
)


@pytest.mark.requirement("SCAN-001")
@pytest.mark.usefixtures("stopped")
async def test_a_page_whose_top_is_left_is_stored_so(
    reading: ReadingUseCases, page_reader: ScriptedPageReader, database: MemoryDatabase
) -> None:
    page_reader.answer = TURNED_PAGE

    _ = await reading.scan(READER, SESSION, SCAN, PHOTO, TAKEN)

    assert [page.orientation for page in database.state.scans[SCAN].pages] == ["left"]


@pytest.mark.requirement("SCAN-004")
@pytest.mark.usefixtures("stopped")
async def test_a_repeated_photo_answers_with_its_orientation_and_is_not_read_again(
    reading: ReadingUseCases, page_reader: ScriptedPageReader
) -> None:
    page_reader.answer = TURNED_PAGE
    _ = await reading.scan(READER, SESSION, SCAN, PHOTO, TAKEN)
    page_reader.answer = TWO_PAGES

    repeated = await reading.scan(READER, SESSION, SCAN, PHOTO, TAKEN)

    assert isinstance(repeated, Scan)
    assert [page.orientation for page in repeated.pages] == ["left"]
    assert page_reader.read_in == ["nl"]


@pytest.mark.requirement("SCAN-004")
async def test_the_identifier_of_a_scan_of_another_session_is_refused(
    reading: ReadingUseCases, stopped: BookId, page_reader: ScriptedPageReader
) -> None:
    page_reader.answer = TWO_PAGES
    _ = await reading.scan(READER, SESSION, SCAN, PHOTO, TAKEN)
    _ = await reading.start(READER, NEXT_SESSION, stopped, START)
    _ = await reading.stop(READER, NEXT_SESSION, STOP)

    assert await reading.scan(READER, NEXT_SESSION, SCAN, PHOTO, TAKEN) == Rejected("scan_conflict")


async def test_finishing_a_book_keeps_the_text_and_the_words(
    reading: ReadingUseCases,
    stopped: BookId,
    page_reader: ScriptedPageReader,
    database: MemoryDatabase,
) -> None:
    page_reader.answer = TWO_PAGES
    _ = await reading.scan(READER, SESSION, SCAN, PHOTO, TAKEN)

    assert await reading.finish_book(READER, stopped, FINISHED) is None
    assert await reading.finish_book(READER, stopped, FINISHED) is None

    assert None not in texts(database)
    assert await counts(reading, SESSION) == (8, 13)


@pytest.mark.requirement("SCAN-010")
@pytest.mark.usefixtures("stopped")
async def test_a_removed_photo_loses_its_pages_and_their_words(
    reading: ReadingUseCases, page_reader: ScriptedPageReader, database: MemoryDatabase
) -> None:
    page_reader.answer = TWO_PAGES
    _ = await reading.scan(READER, SESSION, SCAN, PHOTO, TAKEN)
    page_reader.answer = one_page(14, "The fox leaves.")
    _ = await reading.scan(READER, SESSION, SECOND_SCAN, PHOTO, TAKEN_AFTER)

    assert await reading.remove_scan(READER, SESSION, SCAN) is None
    assert await reading.remove_scan(READER, SESSION, SCAN) is None

    assert texts(database) == ["The fox leaves."]
    assert await counts(reading, SESSION) == (3, 14)


@pytest.mark.requirement("SCAN-019")
@pytest.mark.requirement("SCAN-020")
@pytest.mark.usefixtures("stopped")
async def test_a_retake_takes_the_place_of_a_photo_and_removes_nothing_of_it(
    reading: ReadingUseCases, page_reader: ScriptedPageReader, database: MemoryDatabase
) -> None:
    async def marked() -> list[tuple[ScanId, str]]:
        view = await reading.get(READER, SESSION)
        assert isinstance(view, ReadingSessionView)
        return [(photo.scan, photo.reason) for photo in view.photos_to_retake]

    blurred = ReadPage(number=None, text="A mist.", framing="whole", legibility="poor")
    page_reader.answer = ReadPages(pages=[blurred], model="a-model")
    _ = await reading.scan(READER, SESSION, SCAN, PHOTO, TAKEN)
    assert await marked() == [(SCAN, "unreadable")]

    page_reader.answer = one_page(12, "A fox sees a crow.")
    _ = await reading.scan(READER, SESSION, Retake(SECOND_SCAN, of=SCAN), PHOTO, TAKEN_AFTER)

    assert database.state.scans[SECOND_SCAN].retake_of == SCAN
    assert texts(database) == ["A mist.", "A fox sees a crow."]
    assert await counts(reading, SESSION) == (5, 12)
    assert await marked() == []

    _ = await reading.remove_scan(READER, SESSION, SECOND_SCAN)
    assert await marked() == [(SCAN, "unreadable")]


@pytest.mark.requirement("SCAN-045")
@pytest.mark.usefixtures("stopped")
async def test_a_reading_session_tells_what_each_photo_gives(
    reading: ReadingUseCases, page_reader: ScriptedPageReader
) -> None:
    page_reader.answer = TWO_PAGES
    _ = await reading.scan(READER, SESSION, SCAN, PHOTO, TAKEN)
    page_reader.answer = one_page(13, "The crow sings.")
    _ = await reading.scan(READER, SESSION, SECOND_SCAN, PHOTO, TAKEN_AFTER)

    view = await reading.get(READER, SESSION)

    assert isinstance(view, ReadingSessionView)
    assert view.photo_pages == [
        PagesOfPhoto(
            SCAN,
            [
                PageOfPhoto(is_given=True, number=12, reason=None),
                PageOfPhoto(is_given=False, number=13, reason=None),
            ],
        ),
        PagesOfPhoto(SECOND_SCAN, [PageOfPhoto(is_given=True, number=13, reason=None)]),
    ]


@pytest.mark.requirement("SCAN-027")
@pytest.mark.usefixtures("stopped")
async def test_a_reading_session_names_its_missing_pages(
    reading: ReadingUseCases, page_reader: ScriptedPageReader
) -> None:
    page_reader.answer = one_page(12, "A fox sees a crow.")
    _ = await reading.scan(READER, SESSION, SCAN, PHOTO, TAKEN)
    page_reader.answer = one_page(14, "The fox leaves.")
    _ = await reading.scan(READER, SESSION, SECOND_SCAN, PHOTO, TAKEN_AFTER)

    view = await reading.get(READER, SESSION)

    assert isinstance(view, ReadingSessionView)
    assert [(each.after, each.before, each.count) for each in view.missing_pages] == [(12, 14, 1)]


@pytest.mark.requirement("SCAN-010")
@pytest.mark.usefixtures("stopped")
async def test_a_reading_session_whose_photos_are_all_removed_tells_no_words(
    reading: ReadingUseCases, page_reader: ScriptedPageReader
) -> None:
    page_reader.answer = TWO_PAGES
    _ = await reading.scan(READER, SESSION, SCAN, PHOTO, TAKEN)

    _ = await reading.remove_scan(READER, SESSION, SCAN)

    assert await counts(reading, SESSION) == (None, None)


@pytest.mark.requirement("SCAN-010")
@pytest.mark.usefixtures("stopped")
async def test_a_removed_photo_still_counts_and_is_not_read_again(
    reading: ReadingUseCases, page_reader: ScriptedPageReader, database: MemoryDatabase
) -> None:
    page_reader.answer = TWO_PAGES
    _ = await reading.scan(READER, SESSION, SCAN, PHOTO, TAKEN)
    _ = await reading.remove_scan(READER, SESSION, SCAN)

    repeated = await reading.scan(READER, SESSION, SCAN, PHOTO, TAKEN)

    assert isinstance(repeated, Scan)
    assert repeated.pages == ()
    assert len(page_reader.read_in) == 1
    async with database.begin() as work:
        assert await work.pages.count(SESSION) == 1


@pytest.mark.requirement("SCAN-010")
@pytest.mark.usefixtures("stopped")
async def test_a_photo_that_was_never_stored_is_removed_without_a_fault(
    reading: ReadingUseCases,
) -> None:
    assert await reading.remove_scan(READER, SESSION, SCAN) is None


@pytest.mark.requirement("SCAN-010")
@pytest.mark.usefixtures("stopped")
async def test_a_photo_that_is_removed_before_it_arrives_is_not_read(
    reading: ReadingUseCases, page_reader: ScriptedPageReader, database: MemoryDatabase
) -> None:
    page_reader.answer = TWO_PAGES
    _ = await reading.remove_scan(READER, SESSION, SCAN)

    scanned = await reading.scan(READER, SESSION, SCAN, PHOTO, TAKEN)

    assert isinstance(scanned, Scan)
    assert scanned.pages == ()
    assert page_reader.read_in == []
    assert await counts(reading, SESSION) == (None, None)
    async with database.begin() as work:
        assert await work.pages.count(SESSION) == 1


@pytest.mark.requirement("SCAN-010")
@pytest.mark.usefixtures("stopped")
async def test_a_photo_that_is_removed_while_it_is_read_stores_no_page(
    reading: ReadingUseCases, database: MemoryDatabase
) -> None:
    class RemovedMeanwhile(ScriptedPageReader):
        @override
        async def read(self, photo: Photo, language: Language) -> ReadPages:
            _ = await reading.remove_scan(READER, SESSION, SCAN)
            return TWO_PAGES

    scanned = await replace(reading, page_reader=RemovedMeanwhile()).scan(
        READER, SESSION, SCAN, PHOTO, TAKEN
    )

    assert isinstance(scanned, Scan)
    assert scanned.pages == ()
    assert texts(database) == []


@pytest.mark.requirement("SES-007")
@pytest.mark.usefixtures("stopped")
async def test_a_reading_session_that_is_discarded_while_a_photo_is_read_stores_no_page(
    reading: ReadingUseCases, database: MemoryDatabase
) -> None:
    class DiscardedMeanwhile(ScriptedPageReader):
        @override
        async def read(self, photo: Photo, language: Language) -> ReadPages:
            _ = await reading.discard(READER, SESSION)
            return TWO_PAGES

    scanned = await replace(reading, page_reader=DiscardedMeanwhile()).scan(
        READER, SESSION, SCAN, PHOTO, TAKEN
    )

    assert scanned == Rejected("reading_session_unknown")
    assert database.state.scans == {}


@pytest.mark.requirement("SCAN-002")
async def test_two_reading_sessions_with_the_same_pages_both_count_them(
    reading: ReadingUseCases,
    stopped: BookId,
    page_reader: ScriptedPageReader,
    clock: FixedClock,
) -> None:
    page_reader.answer = TWO_PAGES
    _ = await reading.scan(READER, SESSION, SCAN, PHOTO, TAKEN)
    _ = await reading.start(READER, NEXT_SESSION, stopped, STOP)
    _ = await reading.stop(READER, NEXT_SESSION, FINISHED)
    _ = await reading.scan(READER, NEXT_SESSION, SECOND_SCAN, PHOTO, FINISHED)

    _ = await reading.submit_summary(READER, NEXT_SESSION, "A fox.", FINISHED)
    next_alone = await counts(reading, NEXT_SESSION)
    clock.advance(timedelta(seconds=1))
    # Written before the other summary, on a device that had no connection until now.
    _ = await reading.submit_summary(READER, SESSION, "A crow.", TAKEN)

    assert next_alone == (8, 13)
    assert await counts(reading, NEXT_SESSION) == (8, 13)
    assert await counts(reading, SESSION) == (8, 13)


@pytest.mark.requirement("SCAN-002")
async def test_a_photo_that_arrives_late_counts_in_its_reading_session_and_changes_no_other(
    reading: ReadingUseCases,
    stopped: BookId,
    page_reader: ScriptedPageReader,
    clock: FixedClock,
) -> None:
    page_reader.answer = TWO_PAGES
    _ = await reading.submit_summary(READER, SESSION, "A crow.", TAKEN)
    clock.advance(timedelta(seconds=1))
    _ = await reading.start(READER, NEXT_SESSION, stopped, STOP)
    _ = await reading.stop(READER, NEXT_SESSION, FINISHED)
    _ = await reading.scan(READER, NEXT_SESSION, SECOND_SCAN, PHOTO, FINISHED)
    _ = await reading.submit_summary(READER, NEXT_SESSION, "A fox.", FINISHED)
    clock.advance(timedelta(seconds=1))

    _ = await reading.scan(READER, SESSION, SCAN, PHOTO, TAKEN)

    assert await counts(reading, NEXT_SESSION) == (8, 13)
    assert await counts(reading, SESSION) == (8, 13)

    # Between the two reading sessions.
    _ = await reading.finish_book(READER, stopped, STOP + timedelta(minutes=30))

    assert await counts(reading, NEXT_SESSION) == (8, 13)
    assert await counts(reading, SESSION) == (8, 13)


@pytest.mark.requirement("SCAN-010")
async def test_a_photo_is_removed_only_through_its_own_reading_session(
    reading: ReadingUseCases,
    stopped: BookId,
    page_reader: ScriptedPageReader,
    database: MemoryDatabase,
) -> None:
    page_reader.answer = TWO_PAGES
    _ = await reading.scan(READER, SESSION, SCAN, PHOTO, TAKEN)
    _ = await reading.start(READER, NEXT_SESSION, stopped, START)

    assert await reading.remove_scan(READER, NEXT_SESSION, SCAN) == Rejected("scan_conflict")
    assert await reading.remove_scan(OTHER_READER, SESSION, SCAN) == Rejected(
        "reading_session_unknown"
    )
    assert None not in texts(database)
    assert len(texts(database)) == 2


async def test_an_unknown_book_cannot_be_finished(reading: ReadingUseCases) -> None:
    finished = await reading.finish_book(READER, BookId(UUID(int=999)), FINISHED)

    assert finished == Rejected("book_unknown")


@pytest.mark.requirement("SES-008")
@pytest.mark.usefixtures("stopped")
async def test_the_photos_of_a_hand_in_without_a_summary_count_as_handed_in(
    reading: ReadingUseCases,
    page_reader: ScriptedPageReader,
    database: MemoryDatabase,
    clock: FixedClock,
) -> None:
    page_reader.answer = TWO_PAGES
    _ = await reading.scan(READER, SESSION, SCAN, PHOTO, TAKEN)

    _ = await reading.complete_without_summary(READER, SESSION, FINISHED)
    handed_in_at = clock.now()
    clock.advance(timedelta(minutes=1))
    _ = await reading.scan(READER, SESSION, SECOND_SCAN, PHOTO, TAKEN_AFTER)

    assert database.state.scans[SCAN].handed_in_at == handed_in_at
    assert database.state.scans[SECOND_SCAN].handed_in_at == clock.now()
