"""What the text over page breaks tells of missing pages."""

from collections.abc import Sequence
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from itertools import permutations
from uuid import UUID

import pytest

from dogear_derived.missing import breaks_to_check, missing_between_photos, missing_pages
from dogear_derived.story import passage_parts
from dogear_domain.identifiers import AccountId, BookId, ReadingSessionId, ScanId
from dogear_domain.reading import (
    AwaitingSummary,
    BreakAnswer,
    Framing,
    Legibility,
    Page,
    PageBreak,
    ReadPage,
    Scan,
    new_page,
    new_scan,
)

STOPPED = datetime(2026, 3, 14, 16, 20, tzinfo=UTC)
SESSION = AwaitingSummary(
    id=ReadingSessionId(UUID(int=1)),
    reader=AccountId(UUID(int=100)),
    book=BookId(UUID(int=200)),
    started_at=STOPPED - timedelta(minutes=20),
    stopped_at=STOPPED,
)
PICTURE = ReadPage(number=None, text="", framing="whole", legibility="clear")


def read(
    nth: int,
    number: int | None = None,
    framing: Framing = "whole",
    legibility: Legibility = "clear",
) -> ReadPage:
    """The nth page of the story, with the number that was read on it."""
    text = " ".join(f"page{nth}x{index}" for index in range(40))
    return ReadPage(number=number, text=text, framing=framing, legibility=legibility)


def numbered(nth: int) -> ReadPage:
    return read(nth, nth)


def photo(number: int, *pages: ReadPage, of: int | None = None) -> Scan:
    taken_at = STOPPED + timedelta(seconds=number)
    scanned = new_scan(ScanId(UUID(int=number)), SESSION, pages, "a-model", taken_at)
    assert isinstance(scanned, Scan)
    return replace(scanned, retake_of=None if of is None else ScanId(UUID(int=of)))


def taken(*pages: ReadPage) -> list[Scan]:
    return [photo(nth, each) for nth, each in enumerate(pages, 1)]


def nth_of(page: Page) -> int:
    assert page.text is not None
    return int(page.text.split("x")[0].removeprefix("page"))


def stored(first: int, second: int, answer: BreakAnswer) -> PageBreak:
    pages = [new_page(read(nth)) for nth in (first, second)]
    digests = [page.digest for page in pages if page is not None]
    return PageBreak(digests[0], digests[1], answer, "a-model", "page-break-1")


def asked(scans: Sequence[Scan], *breaks: PageBreak) -> set[tuple[int, int]]:
    wanted = breaks_to_check(scans, SESSION.id, breaks)
    return {(nth_of(first), nth_of(second)) for first, second in wanted}


def checked(scans: Sequence[Scan]) -> list[PageBreak]:
    """Every answer that is asked for, by a checker that knows the story."""
    breaks: list[PageBreak] = []
    while wanted := asked(scans, *breaks):
        breaks.extend(
            stored(first, second, "runs_on" if second == first + 1 else "does_not")
            for first, second in wanted
        )
    return breaks


def gaps(scans: Sequence[Scan], *breaks: PageBreak) -> list[tuple[int, int]]:
    return [(gap.after, gap.before) for gap in missing_pages(scans, SESSION.id, breaks)]


def between(scans: Sequence[Scan], *breaks: PageBreak) -> list[tuple[int, int]]:
    """The photos between which a page is missing, by their number."""
    found = missing_between_photos(scans, SESSION.id, breaks)
    return [(each.after.int, each.before.int) for each in found]


@pytest.mark.requirement("SCAN-035")
@pytest.mark.parametrize(
    ("answer", "expected"),
    [("runs_on", []), ("does_not", [(12, 14)]), ("unclear", [(12, 14)])],
)
def test_only_a_text_that_runs_on_withdraws_a_missing_page(
    answer: BreakAnswer, expected: list[tuple[int, int]]
) -> None:
    scans = taken(numbered(12), numbered(14))

    assert gaps(scans) == [(12, 14)]
    assert gaps(scans, stored(12, 14, answer)) == expected


@pytest.mark.requirement("SCAN-035")
def test_a_misread_number_withdraws_the_page_that_the_photo_shows() -> None:
    scans = taken(numbered(12), read(13, 15), numbered(14))

    assert gaps(scans) == [(12, 14)]
    assert asked(scans) == {(12, 14), (12, 13), (13, 14)}
    assert gaps(scans, stored(12, 13, "runs_on")) == [(12, 14)]
    assert gaps(scans, stored(12, 13, "runs_on"), stored(13, 14, "runs_on")) == []


@pytest.mark.requirement("SCAN-035")
def test_a_misread_number_on_a_spread_withdraws_every_gap_that_it_makes() -> None:
    scans = [photo(1, numbered(12), read(13, 17)), photo(2, numbered(14), numbered(15))]

    assert gaps(scans) == [(12, 14), (15, 17)]
    assert asked(scans) == {(12, 14), (13, 14), (15, 13)}
    assert gaps(scans, stored(13, 14, "runs_on")) == []


@pytest.mark.requirement("SCAN-035")
def test_one_of_two_gaps_is_withdrawn() -> None:
    scans = taken(numbered(12), numbered(14), numbered(16))

    assert gaps(scans, stored(12, 14, "runs_on")) == [(14, 16)]


@pytest.mark.requirement("SCAN-035")
def test_the_text_is_followed_over_a_picture() -> None:
    picture = replace(PICTURE, number=14)
    scans = taken(numbered(12), picture, numbered(15))

    assert gaps(scans) == [(12, 14)]
    assert asked(scans) == {(12, 15)}
    assert gaps(scans, stored(12, 15, "runs_on")) == []


@pytest.mark.requirement("SCAN-036")
@pytest.mark.parametrize(
    ("answer", "expected"), [("runs_on", []), ("does_not", [(1, 2)]), ("unclear", [])]
)
def test_without_numbers_only_a_text_that_does_not_run_on_names_a_missing_page(
    answer: BreakAnswer, expected: list[tuple[int, int]]
) -> None:
    scans = taken(read(1), read(3), read(4))

    assert between(scans) == []
    assert between(scans, *answered(scans, stored(1, 3, answer))) == expected


@pytest.mark.requirement("SCAN-036")
def test_one_number_in_the_passage_leaves_it_to_the_numbers() -> None:
    scans = taken(read(1), read(3), read(4, 9))

    assert asked(scans) == set()
    assert between(scans, stored(1, 3, "does_not")) == []


@pytest.mark.requirement("SCAN-036")
@pytest.mark.parametrize(
    ("order", "expected"),
    [
        ((1, 2, 4, 5, 3), []),
        ((3, 4, 1, 2), []),
        ((2, 3, 1), []),
        ((1, 2, 5, 6), [(2, 3)]),
        ((1, 3, 5, 6, 2), [(2, 3)]),
        ((1, 3, 5, 7), [(1, 2), (2, 3), (3, 4)]),
        ((1, 3, 5, 7, 9), []),
    ],
    ids=[
        "a forgotten page at the end",
        "the later pages first",
        "the first page last",
        "a missing page",
        "one of two forgotten pages at the end",
        "three missing pages",
        "photos in no order of the book",
    ],
)
def test_a_page_that_was_photographed_elsewhere_is_not_missing(
    order: Sequence[int], expected: list[tuple[int, int]]
) -> None:
    scans = taken(*(read(nth) for nth in order))

    assert between(scans, *checked(scans)) == expected


@pytest.mark.requirement("SCAN-036")
def test_no_order_of_all_pages_names_a_missing_one() -> None:
    for order in permutations(range(1, 6)):
        scans = taken(*(read(nth) for nth in order))
        assert between(scans, *checked(scans)) == [], order


def answered(scans: Sequence[Scan], *known: PageBreak) -> list[PageBreak]:
    """As `checked`, with these answers in place of those of the checker."""
    pairs = {(each.first, each.second) for each in known}
    others = [each for each in checked(scans) if (each.first, each.second) not in pairs]
    return [*known, *others]


@pytest.mark.requirement("SCAN-036")
@pytest.mark.parametrize(
    "unclear",
    [[(5, 3)], [(2, 3)], [(3, 4)], [(2, 3), (3, 4)], [(5, 3), (2, 3), (3, 4)]],
    ids=str,
)
def test_a_forgotten_page_leaves_no_warning_where_its_place_is_unclear(
    unclear: Sequence[tuple[int, int]],
) -> None:
    scans = taken(*(read(nth) for nth in (1, 2, 4, 5, 3)))
    known = [stored(first, second, "unclear") for first, second in unclear]

    assert between(scans, *answered(scans, *known)) == []


@pytest.mark.requirement("SCAN-036")
@pytest.mark.parametrize(
    "forgotten",
    [
        [read(3, framing="partial")],
        [read(3, framing="clipped")],
        [read(3, legibility="partly")],
        [read(3, legibility="poor")],
        [PICTURE, read(3)],
    ],
    ids=["partial", "clipped", "partly legible", "poor", "after a picture"],
)
def test_a_forgotten_page_leaves_no_warning_however_it_is_photographed(
    forgotten: Sequence[ReadPage],
) -> None:
    scans = taken(read(1), read(2), read(4), read(5), *forgotten)

    assert between(scans, *checked(scans)) == []


@pytest.mark.requirement("SCAN-036")
def test_later_photos_in_order_and_a_cut_off_first_page_leave_the_warning() -> None:
    first_cut_off = taken(read(1, framing="partial"), read(2), read(4), read(5))
    after_a_picture = taken(read(1), read(2), read(4), read(5), PICTURE, read(6))

    assert between(first_cut_off, *checked(first_cut_off)) == [(2, 3)]
    assert between(after_a_picture, *checked(after_a_picture)) == [(2, 3)]


@pytest.mark.requirement("SCAN-036")
def test_a_first_page_that_starts_a_chapter_leaves_the_warning() -> None:
    one = taken(*(read(nth) for nth in (1, 2, 4, 5)))
    two = taken(*(read(nth) for nth in (1, 2, 4, 5, 7)))
    starts_a_chapter = [stored(nth, 1, "unclear") for nth in (2, 5, 7)]

    assert between(one, *answered(one, *starts_a_chapter)) == [(2, 3)]
    assert between(two, *answered(two, *starts_a_chapter)) == [(2, 3), (4, 5)]


@pytest.mark.requirement("SCAN-036")
def test_no_place_is_named_while_a_check_that_can_explain_it_has_no_answer() -> None:
    scans = taken(*(read(nth) for nth in (1, 2, 4, 5, 3)))
    first_round = [
        stored(first, second, "runs_on" if second == first + 1 else "does_not")
        for first, second in asked(scans)
    ]

    assert asked(scans, *first_round) != set()
    assert between(scans, *first_round) == []


@pytest.mark.requirement("SCAN-036")
def test_a_retake_leaves_the_place_where_it_is() -> None:
    scans = [*taken(read(1, legibility="partly"), read(3)), photo(3, read(1), of=1)]

    assert between(scans, *checked(scans)) == [(1, 2)]


@pytest.mark.requirement("SCAN-037")
def test_a_break_is_checked_only_where_its_answer_can_change_something() -> None:
    assert asked(taken(numbered(12), numbered(13), numbered(14))) == set()
    assert asked(taken(numbered(12), numbered(14))) == {(12, 14)}
    assert asked(taken(numbered(12), numbered(14)), stored(12, 14, "unclear")) == set()
    assert asked(taken(read(1))) == set()
    assert asked([photo(1, read(1), read(2)), photo(2, read(3), read(4))]) == {(2, 3)}
    assert asked(taken(read(1), read(2), read(3)), stored(1, 2, "runs_on")) == {(2, 3)}


@pytest.mark.requirement("SCAN-037")
@pytest.mark.parametrize(
    "bad",
    [
        read(2, framing="partial"),
        read(2, framing="clipped"),
        read(2, legibility="partly"),
        read(2, legibility="poor"),
    ],
    ids=["partial", "clipped", "partly legible", "poor"],
)
def test_a_page_that_is_not_whole_and_clear_is_not_checked(bad: ReadPage) -> None:
    assert asked(taken(read(1), bad, read(3))) == set()
    assert asked(taken(numbered(12), replace(bad, number=14))) == set()


@pytest.mark.requirement("SCAN-037")
def test_a_way_with_a_break_that_does_not_run_on_is_not_asked_further() -> None:
    scans = taken(numbered(12), read(13, 15), numbered(14))

    assert asked(scans, stored(12, 13, "does_not")) == {(12, 14)}


@pytest.mark.requirement("SCAN-037")
def test_a_picture_on_a_photo_of_its_own_is_no_place_to_check() -> None:
    assert asked(taken(read(1), PICTURE, read(3))) == set()
    assert asked([photo(1, read(1)), photo(2, PICTURE, read(3))]) == {(1, 3)}


@pytest.mark.requirement("FOLLOW-007")
def test_the_passage_follows_the_text_over_a_page_break() -> None:
    def parts(scans: Sequence[Scan], *breaks: PageBreak) -> list[list[int]]:
        found = passage_parts(scans, SESSION.id, breaks)
        return [[nth_of(page) for page in part] for part in found]

    with_numbers = taken(numbered(12), numbered(14))
    without = taken(read(1), read(2), read(4))
    later = taken(read(1), read(3), read(2))

    assert parts(with_numbers) == [[12], [14]]
    assert parts(with_numbers, stored(12, 14, "runs_on")) == [[12, 14]]
    assert parts(without, *checked(without)) == [[1, 2], [4]]
    assert parts(later, *checked(later)) == [[1], [3], [2]]
