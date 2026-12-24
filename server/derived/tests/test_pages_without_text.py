"""Pages with only a picture, and blank pages, in a passage."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from itertools import permutations
from uuid import UUID

import pytest

from dogear_derived.missing import missing_pages
from dogear_derived.reading import (
    ReadCount,
    passage,
    photos_not_used,
    photos_to_retake,
    read_count,
)
from dogear_derived.story import absent_before, earlier_sessions, passage_parts
from dogear_domain.identifiers import AccountId, BookId, ReadingSessionId, ScanId
from dogear_domain.reading import AwaitingSummary, Framing, Legibility, ReadPage, Scan, new_scan

STOPPED = datetime(2026, 3, 14, 16, 20, tzinfo=UTC)
SESSION = AwaitingSummary(
    id=ReadingSessionId(UUID(int=1)),
    reader=AccountId(UUID(int=100)),
    book=BookId(UUID(int=200)),
    started_at=STOPPED - timedelta(minutes=20),
    stopped_at=STOPPED,
)
PICTURE = ReadPage(number=None, text="", framing="whole", legibility="clear")


def page(
    number: int | None,
    name: str = "",
    words: int = 40,
    framing: Framing = "whole",
    legibility: Legibility = "clear",
) -> ReadPage:
    text = " ".join(f"{name or number}x{index}" for index in range(words))
    return ReadPage(number=number, text=text, framing=framing, legibility=legibility)


def photo(nth: int, *pages: ReadPage, of: int | None = None) -> Scan:
    """Photo `nth` of the reading session, as a retake of photo `of`."""
    taken_at = STOPPED + timedelta(seconds=nth)
    scanned = new_scan(ScanId(UUID(int=nth)), SESSION, pages, "a-model", taken_at)
    assert isinstance(scanned, Scan)
    return replace(scanned, retake_of=None if of is None else ScanId(UUID(int=of)))


def words(*scans: Scan) -> list[int]:
    return [each.words for each in passage(scans, SESSION.id)]


def missing(*scans: Scan) -> list[tuple[int, int]]:
    return [(gap.after, gap.before) for gap in missing_pages(scans, SESSION.id)]


@pytest.mark.requirement("SCAN-032")
def test_a_picture_page_counts_as_a_page_of_no_words() -> None:
    scans = [photo(1, page(16), PICTURE), photo(2, page(18), page(19))]

    assert read_count(scans, SESSION.id) == ReadCount(words=120, pages=4)
    assert words(*scans) == [40, 0, 40, 40]


@pytest.mark.requirement("SCAN-027")
def test_a_photographed_picture_page_is_not_missing() -> None:
    before, after = photo(1, page(14), page(15)), photo(3, page(18), page(19))

    assert missing(before, photo(2, page(16)), after) == [(16, 18)]
    assert missing(before, photo(2, page(16), PICTURE), after) == []
    assert missing(photo(1, page(16)), photo(2, PICTURE), photo(3, page(18))) == []


@pytest.mark.requirement("SCAN-033")
@pytest.mark.parametrize("number", [25, None], ids=["with a number", "without a number"])
def test_a_picture_page_photographed_twice_is_one_page(number: int | None) -> None:
    right = page(number, "fox")

    assert words(photo(1, PICTURE, right), photo(2, PICTURE, right)) == [0, 40]
    assert words(photo(1, right, PICTURE), photo(2, right, PICTURE)) == [40, 0]


@pytest.mark.requirement("SCAN-033")
def test_two_picture_pages_are_two_pages() -> None:
    assert words(photo(1, PICTURE, PICTURE)) == [0, 0]
    assert words(photo(1, PICTURE), photo(2, PICTURE)) == [0, 0]
    assert words(photo(1, page(16), PICTURE), photo(2, PICTURE, page(19))) == [40, 0, 0, 40]
    # On either side of one page, as two photos can show it.
    assert words(photo(1, PICTURE, page(25)), photo(2, page(25), PICTURE)) == [0, 40, 0]


@pytest.mark.requirement("SCAN-033")
def test_a_photo_of_the_text_alone_leaves_the_picture_page() -> None:
    for scans in permutations([photo(1, PICTURE, page(25)), photo(2, page(25))]):
        assert words(*scans) == [0, 40]


@pytest.mark.requirement("SCAN-030")
@pytest.mark.parametrize("short", [0, 1, 2, 3, 29])
def test_a_page_with_a_misread_number_is_not_lost_to_a_short_one(short: int) -> None:
    one, other = page(16), page(16, "caption", words=short)

    for first, second in ((one, other), (other, one)):
        scans = [photo(1, first), photo(2, second)]
        assert sorted(words(*scans)) == [short, 40]


@pytest.mark.requirement("SCAN-030")
def test_two_readings_of_a_short_page_are_one_page() -> None:
    assert words(photo(1, page(16, "a", words=8)), photo(2, page(16, "b", words=9))) == [9]


@pytest.mark.requirement("SCAN-030")
def test_a_part_of_a_page_is_that_page() -> None:
    assert len(words(photo(1, page(16)), photo(2, page(16, words=12)))) == 1


@pytest.mark.requirement("SCAN-014")
def test_a_photo_with_text_is_better_than_one_without() -> None:
    empty = replace(PICTURE, number=16)

    for seen in (page(16, words=20), page(16, framing="clipped"), page(16, legibility="partly")):
        assert words(photo(1, seen), photo(2, empty)) == [len(seen.text.split())]
        assert words(photo(1, empty), photo(2, seen)) == [len(seen.text.split())]


@pytest.mark.requirement("SCAN-019")
def test_a_part_of_a_page_beside_a_picture_starts_or_ends_the_passage() -> None:
    start, end = page(25, framing="partial"), page(26, framing="partial")

    assert photos_to_retake([photo(1, PICTURE, start), photo(2, end, PICTURE)], SESSION.id) == []


@pytest.mark.requirement("SCAN-022")
def test_a_retake_repairs_the_text_and_keeps_the_picture() -> None:
    blurred = page(None, "mist", legibility="poor")

    assert words(photo(1, PICTURE, blurred), photo(2, PICTURE, page(25), of=1)) == [0, 40]
    assert words(photo(1, blurred), photo(2, PICTURE, page(25), of=1)) == [0, 40]


@pytest.mark.requirement("SCAN-022")
def test_a_retake_can_show_that_an_unreadable_page_was_a_picture() -> None:
    scans = [photo(1, page(None, "mist", legibility="poor")), photo(2, PICTURE, of=1)]

    assert words(*scans) == [0]
    assert photos_to_retake(scans, SESSION.id) == []
    assert photos_not_used(scans, SESSION.id) == [scans[0].id]


@pytest.mark.requirement("SCAN-022")
@pytest.mark.parametrize("seen", [0, 20])
def test_a_retake_repairs_a_page_with_its_number_that_was_read_as_short(seen: int) -> None:
    short = page(17, "caption", words=seen)
    both = [
        photo(1, page(16, legibility="partly"), short),
        photo(2, page(16), page(17), of=1),
    ]

    assert words(*both) == [40, 40]
    assert words(photo(1, short), photo(2, page(17), of=1)) == [40]
    assert words(photo(1, short), photo(2, page(16), page(17), of=1)) == [40, 40]


@pytest.mark.requirement("SCAN-014")
@pytest.mark.requirement("SCAN-034")
def test_only_a_retake_shows_that_an_unreadable_page_with_a_number_was_a_picture() -> None:
    blurred, empty = photo(1, page(16, legibility="poor")), replace(PICTURE, number=16)

    assert words(blurred, photo(2, empty, of=1)) == [0]
    assert words(blurred, photo(2, empty)) == [40]
    assert len(photos_to_retake([blurred, photo(2, empty)], SESSION.id)) == 1


@pytest.mark.requirement("SCAN-033")
def test_a_picture_page_beside_a_numbered_picture_page_is_one_page() -> None:
    numbered = replace(PICTURE, number=15)

    for spread in ((PICTURE, numbered), (numbered, PICTURE)):
        assert words(photo(1, *spread), photo(2, *spread)) == [0, 0]


@pytest.mark.requirement("SCAN-033")
def test_a_misread_number_of_a_picture_page_makes_no_second_page() -> None:
    right, wrong = replace(PICTURE, number=17), replace(PICTURE, number=71)

    assert words(photo(1, page(16), right), photo(2, page(16), wrong)) == [40, 0]


@pytest.mark.requirement("FOLLOW-008")
def test_a_reading_session_with_only_pictures_is_not_one_of_the_earlier_ones() -> None:
    def handed_in(scan: Scan, nth: int) -> Scan:
        stopped = STOPPED + timedelta(days=nth)
        of = ReadingSessionId(UUID(int=nth))
        return replace(scan, session=of, stopped_at=stopped, handed_in_at=stopped)

    scans = [
        handed_in(photo(1, PICTURE), 1),
        handed_in(photo(2, page(50)), 2),
        handed_in(photo(3, page(20)), 3),
        handed_in(photo(4, page(21)), 4),
    ]
    first, last = ReadingSessionId(UUID(int=3)), ReadingSessionId(UUID(int=4))

    assert earlier_sessions(scans, [], first) == []
    assert earlier_sessions(scans, [], last) == [first]
    assert not absent_before(scans, last, [first], [first])


@pytest.mark.requirement("FOLLOW-007")
def test_a_picture_page_neither_divides_a_passage_nor_is_in_a_part() -> None:
    whole = [photo(1, page(16), PICTURE), photo(2, page(18))]
    gap = [photo(1, PICTURE, page(25)), photo(2, PICTURE, page(29))]

    assert [[each.number for each in part] for part in passage_parts(whole, SESSION.id)] == [
        [16, 18]
    ]
    assert passage_parts([photo(1, PICTURE)], SESSION.id) == []
    assert missing(*gap) == [(25, 28)]
    assert [[each.number for each in part] for part in passage_parts(gap, SESSION.id)] == [
        [25],
        [29],
    ]
