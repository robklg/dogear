from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest

from dogear_domain.identifiers import AccountId, BookId, ReadingSessionId, ScanId, SummaryId
from dogear_domain.reading import (
    PAGE_TEXT_MAX_LENGTH,
    SCAN_LIMIT,
    AwaitingSummary,
    Completed,
    Framing,
    Legibility,
    Orientation,
    Page,
    PageText,
    Reading,
    ReadPage,
    Summary,
    SummaryText,
    count_words,
    framing_named,
    legibility_named,
    may_scan,
    new_scan,
    orientation_named,
    word_runs,
)
from dogear_domain.rejection import Rejected

START = datetime(2026, 3, 14, 16, 0, tzinfo=UTC)
STOP = START + timedelta(minutes=20)
SCANNED = STOP + timedelta(minutes=1)
SESSION = ReadingSessionId(UUID(int=1))
READER = AccountId(UUID(int=2))
BOOK = BookId(UUID(int=3))
SCAN = ScanId(UUID(int=4))

READING = Reading(id=SESSION, reader=READER, book=BOOK, started_at=START)
AWAITING_SUMMARY = AwaitingSummary(
    id=SESSION, reader=READER, book=BOOK, started_at=START, stopped_at=STOP
)
COMPLETED = Completed(
    id=SESSION,
    reader=READER,
    book=BOOK,
    started_at=START,
    stopped_at=STOP,
    summary=Summary(id=SummaryId(UUID(int=5)), text=SummaryText("A fox."), written_at=SCANNED),
)


@pytest.mark.parametrize(
    ("text", "words"),
    [
        ("A fox outwits a crow.", 5),
        ("  A fox\n\noutwits   a crow  ", 5),
        ("The crow - a vain bird - sang …", 6),
        ("“Sing!” said the fox.", 4),
        ("Chapter 12", 2),
        ("The fox was hun-\ngry.", 4),
        ("Twenty-one crows", 2),
        ("... — !", 0),
        ("", 0),
    ],
)
def test_words_are_the_runs_of_text_that_hold_a_letter_or_a_digit(text: str, words: int) -> None:
    assert count_words(text) == words


@pytest.mark.requirement("SCAN-003")
@pytest.mark.parametrize("session", [AWAITING_SUMMARY, COMPLETED])
def test_a_stopped_reading_session_takes_a_photo(session: AwaitingSummary | Completed) -> None:
    assert may_scan(session, scans_so_far=0) == session


@pytest.mark.requirement("SCAN-003")
def test_a_reading_session_that_runs_takes_no_photo() -> None:
    assert may_scan(READING, scans_so_far=0) == Rejected("reading_session_not_stopped")


@pytest.mark.requirement("SCAN-003")
def test_a_reading_session_takes_no_more_than_sixty_photos() -> None:
    assert SCAN_LIMIT == 60
    assert may_scan(AWAITING_SUMMARY, scans_so_far=59) == AWAITING_SUMMARY
    assert may_scan(AWAITING_SUMMARY, scans_so_far=60) == Rejected("scans_too_many")


def read(number: int | None, text: str) -> ReadPage:
    return ReadPage(number=number, text=text, framing="whole", legibility="clear")


def test_a_scan_holds_each_page_with_its_words_and_the_model_that_read_it() -> None:
    pages = [read(12, " A fox. "), read(None, "The end")]
    scan = new_scan(SCAN, AWAITING_SUMMARY, pages, "a-model", SCANNED)

    assert not isinstance(scan, Rejected)
    assert (scan.id, scan.session, scan.stopped_at, scan.taken_at, scan.model) == (
        SCAN,
        SESSION,
        STOP,
        SCANNED,
        "a-model",
    )
    assert [(page.number, page.words, page.text) for page in scan.pages] == [
        (12, 2, "A fox."),
        (None, 2, "The end"),
    ]


@pytest.mark.requirement("SCAN-001")
def test_each_page_of_a_scan_keeps_its_own_framing_and_legibility() -> None:
    left = ReadPage(number=12, text="A fox.", framing="partial", legibility="partly")
    right = ReadPage(number=13, text="The end.", framing="clipped", legibility="poor")

    scan = new_scan(SCAN, AWAITING_SUMMARY, [left, right], "m", SCANNED)

    assert not isinstance(scan, Rejected)
    assert [(page.number, page.framing, page.legibility) for page in scan.pages] == [
        (12, "partial", "partly"),
        (13, "clipped", "poor"),
    ]


@pytest.mark.requirement("SCAN-001")
@pytest.mark.parametrize("orientation", ["top", "right", "bottom", "left"])
def test_a_page_of_a_scan_keeps_its_orientation(orientation: Orientation) -> None:
    turned = ReadPage(
        number=12, text="A fox.", framing="whole", legibility="clear", orientation=orientation
    )

    scan = new_scan(SCAN, AWAITING_SUMMARY, [turned], "m", SCANNED)

    assert not isinstance(scan, Rejected)
    assert [page.orientation for page in scan.pages] == [orientation]


@pytest.mark.requirement("SCAN-001")
def test_a_page_that_is_read_without_an_orientation_has_none() -> None:
    scan = new_scan(SCAN, AWAITING_SUMMARY, [read(12, "A fox.")], "m", SCANNED)

    assert not isinstance(scan, Rejected)
    assert [page.orientation for page in scan.pages] == [None]


@pytest.mark.requirement("SCAN-001")
def test_a_page_without_text_keeps_its_orientation() -> None:
    turned = ReadPage(number=12, text="", framing="whole", legibility="clear", orientation="bottom")

    scan = new_scan(SCAN, AWAITING_SUMMARY, [turned], "m", SCANNED)

    assert not isinstance(scan, Rejected)
    assert [(page.words, page.orientation) for page in scan.pages] == [(0, "bottom")]


@pytest.mark.parametrize("name", ["", "Left", "whole"])
def test_a_name_that_is_no_orientation_is_none(name: str) -> None:
    assert orientation_named(name) is None
    assert orientation_named("left") == "left"


@pytest.mark.requirement("SCAN-032")
@pytest.mark.parametrize("text", ["", "   ", "— …"])
def test_a_whole_and_clear_page_without_a_word_is_a_page_of_no_words(text: str) -> None:
    scan = new_scan(SCAN, AWAITING_SUMMARY, [read(None, text)], "m", SCANNED)

    assert not isinstance(scan, Rejected)
    assert [(page.words, page.text) for page in scan.pages] == [(0, "")]


@pytest.mark.requirement("SCAN-032")
@pytest.mark.parametrize(
    ("framing", "legibility"),
    [("whole", "poor"), ("whole", "partly"), ("clipped", "clear"), ("partial", "clear")],
)
def test_a_page_whose_words_may_be_unseen_is_no_page_without_text(
    framing: Framing, legibility: Legibility
) -> None:
    unseen = ReadPage(number=12, text="", framing=framing, legibility=legibility)
    scan = new_scan(SCAN, AWAITING_SUMMARY, [unseen, read(13, "The end.")], "m", SCANNED)

    assert not isinstance(scan, Rejected)
    assert [page.number for page in scan.pages] == [13]


@pytest.mark.parametrize("name", ["", "Whole", "clear"])
def test_a_name_that_is_no_framing_is_none(name: str) -> None:
    assert framing_named(name) is None
    assert framing_named("clipped") == "clipped"


@pytest.mark.parametrize("name", ["", "Poor", "whole"])
def test_a_name_that_is_no_legibility_is_none(name: str) -> None:
    assert legibility_named(name) is None
    assert legibility_named("poor") == "poor"


def test_pages_of_the_same_text_have_the_same_digest() -> None:
    pages = [read(None, "A fox."), read(None, " A fox. ")]
    scan = new_scan(SCAN, AWAITING_SUMMARY, pages, "m", SCANNED)

    assert not isinstance(scan, Rejected)
    first, second = scan.pages
    assert first.digest == second.digest
    assert first == Page(
        number=None,
        words=2,
        digest=first.digest,
        text=PageText("A fox."),
        framing="whole",
        legibility="clear",
    )


@pytest.mark.requirement("SCAN-013")
def test_the_runs_of_three_words_ignore_case_punctuation_and_line_breaks() -> None:
    assert word_runs("The hun-\ngry fox, SEES.") == {"the hungry fox", "hungry fox sees"}
    assert word_runs("one two") == set()


@pytest.mark.parametrize("number", [0, -1, 100_001])
def test_a_number_that_no_page_can_have_is_left_out(number: int) -> None:
    scan = new_scan(SCAN, AWAITING_SUMMARY, [read(number, "A fox.")], "m", SCANNED)

    assert not isinstance(scan, Rejected)
    assert scan.pages[0].number is None


@pytest.mark.parametrize(
    "pages",
    [
        [],
        [ReadPage(number=1, text=" ", framing="whole", legibility="poor")],
        [read(1, "a " * PAGE_TEXT_MAX_LENGTH)],
    ],
    ids=["no page", "unreadable", "too long"],
)
def test_a_photo_without_a_readable_page_is_refused(pages: list[ReadPage]) -> None:
    scan = new_scan(SCAN, AWAITING_SUMMARY, pages, "m", SCANNED)

    assert scan == Rejected("page_not_recognised")
