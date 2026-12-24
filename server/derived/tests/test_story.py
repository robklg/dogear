"""What the story notes of a passage are written from."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest

from dogear_derived.story import absent_before, earlier_sessions, passage_parts
from dogear_domain.identifiers import AccountId, BookId, ReadingSessionId, ScanId
from dogear_domain.reading import AwaitingSummary, Legibility, ReadPage, Scan, new_scan

START = datetime(2026, 3, 1, 16, 0, tzinfo=UTC)


def session(nth: int) -> ReadingSessionId:
    return ReadingSessionId(UUID(int=nth))


def page(number: int | None, name: str = "", legibility: Legibility = "clear") -> ReadPage:
    name = name or f"page{number}"
    text = " ".join(f"{name}x{index}" for index in range(40))
    return ReadPage(number=number, text=text, framing="whole", legibility=legibility)


def photo(
    nth: int, *pages: ReadPage, of: int = 1, day: int | None = None, handed_in: bool = True
) -> Scan:
    """Photo `nth` of reading session `of`, which stopped on that day, else on day `of`."""
    stopped_at = START + timedelta(days=of if day is None else day)
    stopped = AwaitingSummary(
        id=session(of),
        reader=AccountId(UUID(int=100)),
        book=BookId(UUID(int=200)),
        started_at=stopped_at - timedelta(minutes=20),
        stopped_at=stopped_at,
    )
    taken_at = stopped_at + timedelta(seconds=nth)
    scanned = new_scan(ScanId(UUID(int=nth)), stopped, pages, "a-model", taken_at)
    assert isinstance(scanned, Scan)
    return replace(scanned, handed_in_at=taken_at if handed_in else None)


def parts(*pages: ReadPage) -> list[list[int | str | None]]:
    """The page numbers of each part; a page without a number by its first word."""
    scans = [photo(nth, each) for nth, each in enumerate(pages, 1)]
    return [
        [each.number or (each.text or "").split("x")[0] for each in part]
        for part in passage_parts(scans, session(1))
    ]


@pytest.mark.requirement("FOLLOW-007")
@pytest.mark.parametrize(
    ("pages", "expected"),
    [
        ((page(12), page(13)), [[12, 13]]),
        ((page(12), page(14)), [[12], [14]]),
        ((page(11), page(None, "a"), page(14)), [[11], ["a"], [14]]),
        ((page(11), page(12, legibility="poor"), page(13)), [[11], [13]]),
        ((page(11, legibility="poor"), page(12), page(13)), [[12, 13]]),
        ((page(12), page(40)), [[12, 40]]),
        ((page(12, legibility="partly"),), [[12]]),
        ((page(12, legibility="poor"),), []),
    ],
    ids=[
        "in a row",
        "a missing page",
        "a page of unknown place in a gap",
        "an unreadable page in the middle",
        "an unreadable page at the start",
        "a jump that is a misread number",
        "a partly readable page",
        "only an unreadable page",
    ],
)
def test_a_passage_is_divided_where_pages_are_absent(
    pages: tuple[ReadPage, ...], expected: list[list[int | str | None]]
) -> None:
    assert parts(*pages) == expected


@pytest.mark.requirement("FOLLOW-007")
def test_the_number_of_an_unreadable_page_does_not_move_it() -> None:
    assert parts(page(12), page(73, legibility="poor"), page(14)) == [[12], [14]]


@pytest.mark.requirement("FOLLOW-007")
def test_a_passage_is_not_divided_between_facing_pages() -> None:
    scans = [photo(1, page(12), page(None, "a")), photo(2, page(15), page(16))]

    assert [len(part) for part in passage_parts(scans, session(1))] == [2, 2]


@pytest.mark.requirement("FOLLOW-007")
def test_facing_pages_stay_together_where_one_number_was_read_wrongly() -> None:
    scans = [photo(1, page(11), page(12)), photo(2, page(12, "fourteen"), page(15))]

    assert [len(part) for part in passage_parts(scans, session(1))] == [2, 2]


@pytest.mark.requirement("FOLLOW-002")
@pytest.mark.parametrize(
    ("before", "own"),
    [
        ((page(10), page(11)), (page(12, legibility="poor"), page(13))),
        ((page(10), page(11, legibility="poor")), (page(12),)),
        ((), (page(12, legibility="poor"), page(13))),
        ((page(None, "a"), page(None, "b", legibility="poor")), (page(None, "c"),)),
        ((page(10), page(11), page(900)), (page(20),)),
    ],
    ids=[
        "the passage starts unreadable",
        "the one before ends unreadable",
        "the first reading session starts unreadable",
        "unreadable without numbers",
        "a stray number before",
    ],
)
def test_unreadable_and_stray_pages_count_as_absent_before_the_passage(
    before: tuple[ReadPage, ...], own: tuple[ReadPage, ...]
) -> None:
    scans = [photo(2, *own, of=5)]
    if before:
        scans.append(photo(1, *before, of=2))
    found = [session(2)] if before else []

    assert absent_before(scans, session(5), found, found)


@pytest.mark.requirement("FOLLOW-007")
def test_a_page_without_stored_text_is_left_out() -> None:
    old = photo(1, page(12), page(13))
    cleared = replace(old, pages=[replace(old.pages[0], text=None), old.pages[1]])

    assert [[each.number for each in part] for part in passage_parts([cleared], session(1))] == [
        [13]
    ]


def earlier(*scans: Scan, finishes: tuple[int, ...] = (), now: int = 5) -> list[int]:
    moments = [START + timedelta(days=day, hours=1) for day in finishes]
    return [found.int for found in earlier_sessions(scans, moments, session(now))]


@pytest.mark.requirement("FOLLOW-008")
def test_the_middle_page_number_orders_the_reading_sessions() -> None:
    read_in_another_order = [
        photo(1, page(30), page(31), of=2),
        photo(2, page(10), page(11), of=3),
        photo(3, page(50), of=4),
        photo(4, page(40), of=5),
    ]

    assert earlier(*read_in_another_order) == [3, 2]


@pytest.mark.requirement("FOLLOW-008")
def test_one_stray_number_changes_nothing() -> None:
    scans = [
        photo(1, page(10), page(11), page(900), of=2),
        photo(2, page(20), of=5),
    ]

    assert earlier(*scans) == [2]


@pytest.mark.requirement("FOLLOW-008")
def test_the_stop_orders_them_when_one_lacks_numbers() -> None:
    scans = [
        photo(1, page(90), of=2),
        photo(2, page(None, "a"), of=3),
        photo(3, page(20), of=5),
        photo(4, page(10), of=6),
    ]

    assert earlier(*scans) == [2, 3]


@pytest.mark.requirement("FOLLOW-008")
def test_only_handed_in_reading_sessions_with_pages_count() -> None:
    removed = replace(photo(2, page(3), of=3), pages=())
    scans = [photo(1, page(1), of=2, handed_in=False), removed, photo(3, page(20), of=5)]

    assert earlier(*scans) == []


@pytest.mark.requirement("FOLLOW-008")
def test_the_last_finish_before_the_reading_session_is_the_bound() -> None:
    scans = [
        photo(1, page(10), of=2),
        photo(2, page(12), of=4),
        photo(3, page(20), of=5),
        photo(4, page(8), of=7),
    ]

    assert earlier(*scans, finishes=(1, 3, 6)) == [4]


@pytest.mark.requirement("FOLLOW-002")
@pytest.mark.parametrize(
    ("before", "noted", "first", "expected"),
    [
        ((10, 11), True, 12, False),
        ((10, 11), True, 13, True),
        ((10, 11), False, 12, True),
        ((), True, 40, False),
    ],
    ids=["no gap", "a page between", "an earlier one without notes", "nothing earlier"],
)
def test_it_is_told_whether_pages_are_absent_before_the_passage(
    before: tuple[int, ...], first: int, *, noted: bool, expected: bool
) -> None:
    scans = [photo(2, page(first), of=5)]
    if before:
        scans.append(photo(1, *(page(number) for number in before), of=2))
    found = [session(2)] if before else []

    assert absent_before(scans, session(5), found, found if noted else []) is expected
