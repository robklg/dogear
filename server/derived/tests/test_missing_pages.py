"""Which pages of a passage no photo shows."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest

from dogear_derived.missing import missing_pages
from dogear_derived.reading import MissingPages
from dogear_domain.identifiers import AccountId, BookId, ReadingSessionId, ScanId
from dogear_domain.reading import AwaitingSummary, Legibility, ReadPage, Scan, new_scan

STOPPED = datetime(2026, 3, 14, 16, 20, tzinfo=UTC)
SESSION = AwaitingSummary(
    id=ReadingSessionId(UUID(int=1)),
    reader=AccountId(UUID(int=100)),
    book=BookId(UUID(int=200)),
    started_at=STOPPED - timedelta(minutes=20),
    stopped_at=STOPPED,
)
OTHER_SESSION = replace(SESSION, id=ReadingSessionId(UUID(int=2)))


def prose(name: str) -> str:
    """The words of an invented page, each with runs of its own."""
    return " ".join(f"{name}x{index}" for index in range(100))


def page(number: int | None, name: str, legibility: Legibility = "clear") -> ReadPage:
    return ReadPage(number=number, text=prose(name), framing="whole", legibility=legibility)


def at(number: int) -> ReadPage:
    return page(number, f"page{number}")


def blank(name: str) -> ReadPage:
    """A page whose photo shows no number."""
    return page(None, name)


def poor(number: int | None, name: str) -> ReadPage:
    return page(number, name, legibility="poor")


def photo(
    number: int, *pages: ReadPage, of: int | None = None, session: AwaitingSummary = SESSION
) -> Scan:
    """Photo `number` of a session, taken in that order, as a retake of photo `of`."""
    taken_at = STOPPED + timedelta(seconds=number)
    scanned = new_scan(ScanId(UUID(int=number)), session, pages, "a-model", taken_at)
    assert isinstance(scanned, Scan)
    return replace(scanned, retake_of=None if of is None else ScanId(UUID(int=of)))


def taken(*pages: ReadPage) -> list[Scan]:
    """One photo for each page, in that order."""
    return [photo(nth, each) for nth, each in enumerate(pages, 1)]


def missing(*scans: Scan) -> list[tuple[int, int, int]]:
    return [(each.after, each.before, each.count) for each in missing_pages(scans, SESSION.id)]


@pytest.mark.requirement("SCAN-026")
@pytest.mark.requirement("SCAN-027")
@pytest.mark.parametrize(
    ("scans", "expected"),
    [
        (taken(at(11), blank("a"), blank("b"), at(14)), []),
        (taken(at(12), at(14)), [(12, 14, 1)]),
        (taken(at(12), at(15)), [(12, 15, 2)]),
        ([photo(1, at(11), blank("a")), photo(2, at(14))], [(12, 14, 1)]),
        (taken(at(11), blank("a"), at(14)), [(11, 14, 1)]),
        (taken(at(12), at(14), blank("a")), []),
        (taken(at(12), at(40)), []),
    ],
    ids=[
        "two pages without a number between",
        "one page between",
        "two pages between",
        "a page without a number on one photo with 11",
        "a page without a number between",
        "a page without a number afterwards",
        "a large jump",
    ],
)
def test_missing_pages_follow_from_the_numbers_and_the_order_of_the_photos(
    scans: list[Scan], expected: list[tuple[int, int, int]]
) -> None:
    assert missing(*scans) == expected


@pytest.mark.requirement("SCAN-027")
def test_one_or_two_missing_pages_are_named_and_no_more() -> None:
    assert missing(*taken(at(12), at(13))) == []
    assert missing(*taken(at(12), at(16))) == []
    assert missing(*taken(at(12), blank("a"), at(16))) == [(12, 16, 2)]


@pytest.mark.requirement("SCAN-026")
def test_a_spread_that_shows_one_number_places_both_of_its_pages() -> None:
    left = [photo(1, at(12), blank("a")), photo(2, at(14), blank("b"))]
    right = [photo(1, blank("a"), at(13)), photo(2, blank("b"), at(15))]
    skipped = [photo(1, at(12), blank("a")), photo(2, at(16), blank("b"))]

    assert missing(*left) == []
    assert missing(*right) == []
    assert missing(*skipped) == [(13, 16, 2)]


@pytest.mark.requirement("SCAN-027")
def test_more_pages_without_a_number_than_there_is_room_for_name_none() -> None:
    assert missing(*taken(at(12), blank("a"), blank("b"), at(14))) == []


@pytest.mark.requirement("SCAN-027")
def test_a_page_without_a_number_before_the_first_numbered_one_silences_nothing() -> None:
    assert missing(*taken(blank("a"), at(12), at(14))) == [(12, 14, 1)]


@pytest.mark.requirement("SCAN-031")
def test_a_page_with_the_number_of_another_is_placed_by_the_photos_around_it() -> None:
    misread = page(18, "sixteen")
    ending = photo(3, at(18), at(19))

    assert missing(photo(1, at(15)), photo(2, misread), ending) == [(15, 18, 1)]
    assert missing(photo(1, at(16)), photo(2, misread), ending) == []


@pytest.mark.requirement("SCAN-031")
def test_two_pages_with_one_number_that_fits_neither_name_no_missing_page() -> None:
    scans = taken(at(15), page(18, "a"), page(18, "b"), at(20), at(22))

    assert missing(*scans) == [(20, 22, 1)]


@pytest.mark.requirement("SCAN-027")
def test_a_stray_number_names_no_page() -> None:
    assert missing(*taken(at(12), at(13), at(74), at(14))) == []


@pytest.mark.requirement("SCAN-027")
def test_the_order_of_the_photos_does_not_name_a_page_that_is_there() -> None:
    assert missing(*taken(at(14), at(12))) == [(12, 14, 1)]
    assert missing(*taken(at(12), at(14), at(13))) == []


@pytest.mark.requirement("SCAN-027")
def test_each_place_with_missing_pages_is_named_in_ascending_order() -> None:
    scans = taken(at(20), at(22), at(12), at(14))

    assert missing(*scans) == [(12, 14, 1), (20, 22, 1)]


@pytest.mark.requirement("SCAN-026")
def test_a_page_of_poor_legibility_is_placed_without_its_number() -> None:
    for number in (None, 12, 13, 14, 409):
        assert missing(*taken(at(12), poor(number, "a"), at(14))) == []
        assert missing(*taken(at(12), poor(number, "a"), at(15))) == [(12, 15, 1)]


@pytest.mark.requirement("SCAN-027")
def test_a_missing_page_is_named_until_it_is_photographed() -> None:
    gap = taken(at(12), at(14))
    added = photo(3, at(13))

    assert missing(*gap, added) == []
    assert missing(*gap, replace(added, pages=())) == [(12, 14, 1)]


@pytest.mark.requirement("SCAN-026")
def test_a_retake_keeps_the_place_of_its_page() -> None:
    scans = [photo(1, at(12)), photo(2, poor(None, "a")), photo(3, at(14))]

    assert missing(*scans, photo(4, blank("b"), of=2)) == []


@pytest.mark.requirement("SCAN-027")
def test_without_two_numbers_no_page_is_named() -> None:
    assert missing() == []
    assert missing(photo(1, at(12))) == []
    assert missing(*taken(blank("a"), blank("b"))) == []
    elsewhere = photo(3, at(13), session=OTHER_SESSION)
    assert missing(*taken(at(12), at(14)), elsewhere) == [(12, 14, 1)]


@pytest.mark.requirement("SCAN-026")
@pytest.mark.requirement("SCAN-027")
def test_a_page_without_a_number_keeps_its_place_when_another_is_photographed_later() -> None:
    gap = taken(at(11), blank("a"), at(14))

    assert missing(*gap, photo(4, at(12))) == []
    assert missing(*gap, photo(4, at(13))) == []
    assert missing(*taken(at(11), blank("a"), at(15), at(12))) == [(12, 15, 1)]
    unreadable = taken(at(11), poor(12, "a"), poor(13, "b"), at(14))
    assert missing(*unreadable, photo(5, at(12))) == []


@pytest.mark.requirement("SCAN-027")
def test_a_page_that_fits_nowhere_silences_the_places_photographed_before_it() -> None:
    assert missing(*taken(at(12), at(14), blank("a"), blank("b"), at(16))) == []
    assert missing(*taken(at(12), at(14), blank("a"), blank("b"), blank("c"), at(17))) == []
    # Numbers this far apart say nothing of where a page between them belongs.
    assert missing(*taken(at(12), at(14), blank("a"), at(40))) == []


@pytest.mark.requirement("SCAN-027")
def test_a_stray_number_that_was_photographed_between_two_may_be_one_of_them() -> None:
    assert missing(*taken(at(12), at(74), at(14))) == []
    assert missing(*taken(at(12), at(74), at(15))) == [(12, 15, 1)]


@pytest.mark.requirement("SCAN-027")
def test_a_page_that_is_added_afterwards_leaves_the_other_missing_one_named() -> None:
    assert missing(*taken(at(12), at(15), at(14))) == [(12, 14, 1)]
    assert missing(*taken(at(12), at(16), at(15))) == [(12, 15, 2)]
    # Three are missing: a gap that is too large to name.
    assert missing(*taken(at(12), at(17), at(16))) == []
    assert missing(*taken(at(16), at(17), at(18), at(12), at(13), at(14))) == [(14, 16, 1)]
    spreads = [
        photo(1, at(12), blank("a")),
        photo(2, at(16), blank("b")),
        photo(3, at(18), blank("c")),
    ]
    assert missing(*spreads, photo(4, at(14))) == [(14, 16, 1)]


@pytest.mark.requirement("SCAN-029")
def test_more_pages_between_two_numbers_than_there_is_room_for_name_none_at_all() -> None:
    # The reader saw that they skipped a page, and took it at once.
    assert missing(*taken(at(10), blank("a"), at(11), at(13))) == []
    assert missing(*taken(at(10), blank("a"), at(11), at(14))) == []


@pytest.mark.requirement("SCAN-029")
def test_no_page_is_missing_between_the_two_pages_of_a_photo() -> None:
    misread = [photo(1, at(12), at(14)), photo(2, at(14), at(15))]

    assert missing(*misread) == []


@pytest.mark.requirement("SCAN-027")
def test_the_value_of_a_place_with_missing_pages() -> None:
    assert missing_pages(taken(at(12), at(14)), SESSION.id) == [
        MissingPages(after=12, before=14, count=1)
    ]
