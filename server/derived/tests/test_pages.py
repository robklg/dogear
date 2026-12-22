from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest

from dogear_derived.reading import last_page, words_per_minute, words_read
from dogear_domain.identifiers import AccountId, BookId, ReadingSessionId, ScanId
from dogear_domain.reading import AwaitingSummary, Scan, new_scan

START = datetime(2026, 3, 14, 16, 0, tzinfo=UTC)
DAY = timedelta(days=1)


def session(number: int, minutes: int = 20) -> AwaitingSummary:
    """The reading session of day `number`."""
    started = START + number * DAY
    return AwaitingSummary(
        id=ReadingSessionId(UUID(int=number)),
        reader=AccountId(UUID(int=100)),
        book=BookId(UUID(int=200)),
        started_at=started,
        stopped_at=started + timedelta(minutes=minutes),
    )


FIRST = session(1)
SECOND = session(2)


def scan(number: int, of: AwaitingSummary, *pages: tuple[int | None, str]) -> Scan:
    scanned = new_scan(
        ScanId(UUID(int=number)), of, pages, "a-model", of.stopped_at + timedelta(seconds=number)
    )
    assert isinstance(scanned, Scan)
    return scanned


@pytest.mark.requirement("SCAN-002")
def test_the_words_of_a_session_are_those_of_its_pages() -> None:
    scans = [scan(1, FIRST, (1, "one two three"), (2, "four five")), scan(2, FIRST, (3, "six"))]

    assert words_read(scans, [], FIRST.id) == 6


@pytest.mark.requirement("SCAN-002")
def test_a_page_number_counts_once_in_a_session() -> None:
    scans = [scan(1, FIRST, (1, "one two")), scan(2, FIRST, (1, "one two"), (2, "three"))]

    assert words_read(scans, [], FIRST.id) == 3


@pytest.mark.requirement("SCAN-002")
def test_a_page_counted_in_an_earlier_session_does_not_count_again() -> None:
    scans = [scan(2, SECOND, (7, "a b"), (8, "c")), scan(1, FIRST, (7, "a b"))]

    assert words_read(scans, [], FIRST.id) == 2
    assert words_read(scans, [], SECOND.id) == 1


@pytest.mark.requirement("SCAN-002")
def test_after_the_book_is_finished_a_page_counts_again() -> None:
    scans = [scan(1, FIRST, (7, "a b")), scan(2, SECOND, (7, "a b"))]
    finished = [FIRST.stopped_at + timedelta(hours=1)]

    assert words_read(scans, finished, FIRST.id) == 2
    assert words_read(scans, finished, SECOND.id) == 2


@pytest.mark.requirement("SCAN-002")
def test_pages_without_a_number_count_unless_the_session_has_the_same_text() -> None:
    scans = [
        scan(1, FIRST, (None, "a b"), (None, "c d e")),
        scan(2, FIRST, (None, "a b")),
        scan(3, SECOND, (None, "a b")),
    ]

    assert words_read(scans, [], FIRST.id) == 5
    assert words_read(scans, [], SECOND.id) == 2


@pytest.mark.requirement("SCAN-002")
def test_a_page_photographed_again_in_its_session_counts_as_last_read() -> None:
    scans = [scan(1, FIRST, (12, "cut off")), scan(2, FIRST, (12, "the whole of the page"))]

    assert words_read(scans, [], FIRST.id) == 5


def test_a_session_without_a_scan_has_no_word() -> None:
    assert words_read([], [], FIRST.id) == 0
    assert last_page([], FIRST.id) is None


def test_the_last_page_of_a_session_is_its_highest_number() -> None:
    scans = [
        scan(1, FIRST, (12, "a"), (None, "b")),
        scan(2, FIRST, (11, "c")),
        scan(3, SECOND, (40, "d")),
    ]

    assert last_page(scans, FIRST.id) == 12


def test_words_per_minute_are_the_words_over_the_reading_time() -> None:
    assert words_per_minute(session(1, minutes=20), 2500) == 125
    assert words_per_minute(session(1, minutes=0), 2500) is None
    assert words_per_minute(session(1), 0) is None
