from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest

from dogear_derived.reading import ReadCount, last_page, passage, read_count, words_per_minute
from dogear_domain.identifiers import AccountId, BookId, ReadingSessionId, ScanId, SummaryId
from dogear_domain.reading import (
    AwaitingSummary,
    Completed,
    ReadPage,
    Scan,
    Summary,
    SummaryText,
    new_scan,
)

START = datetime(2026, 3, 14, 16, 0, tzinfo=UTC)
DAY = timedelta(days=1)
AT_ONCE = timedelta(0)


def session(number: int, minutes: int = 20, written_after: timedelta = AT_ONCE) -> Completed:
    """The reading session of day `number`, handed in this long after its stop."""
    started = START + number * DAY
    stopped = started + timedelta(minutes=minutes)
    return Completed(
        id=ReadingSessionId(UUID(int=number)),
        reader=AccountId(UUID(int=100)),
        book=BookId(UUID(int=200)),
        started_at=started,
        stopped_at=stopped,
        summary=Summary(
            id=SummaryId(UUID(int=number)),
            text=SummaryText("A fox outwits a crow."),
            written_at=stopped + written_after,
        ),
    )


def unfinished(of: Completed) -> AwaitingSummary:
    """The reading session before its summary was handed in."""
    return AwaitingSummary(
        id=of.id,
        reader=of.reader,
        book=of.book,
        started_at=of.started_at,
        stopped_at=of.stopped_at,
    )


FIRST = session(1)
SECOND = session(2)


def words_read(scans: list[Scan], of: ReadingSessionId) -> int:
    return read_count(scans, of).words


def pages_read(scans: list[Scan], of: ReadingSessionId) -> int:
    return read_count(scans, of).pages


def scan(number: int, of: AwaitingSummary | Completed, *pages: tuple[int | None, str]) -> Scan:
    read = [
        ReadPage(number=printed, text=text, framing="whole", legibility="clear")
        for printed, text in pages
    ]
    scanned = new_scan(
        ScanId(UUID(int=number)), of, read, "a-model", of.stopped_at + timedelta(seconds=number)
    )
    assert isinstance(scanned, Scan)
    # A device with a connection hands in the summary when it is written.
    return replace(
        scanned, handed_in_at=of.summary.written_at if isinstance(of, Completed) else None
    )


def prose(name: str, start: int, stop: int) -> str:
    """Words `start` to `stop` of an invented page, each with runs of its own."""
    return " ".join(f"{name}{index}" for index in range(start, stop))


PAGE = prose("fox", 0, 100)
# The same page as a second reading gives it, with one word read differently.
READ_AGAIN = PAGE.replace("fox50", "box50")
OTHER = prose("crow", 0, 100)
HALF = prose("fox", 0, 50)
REST = prose("fox", 50, 100)


def numbers(scans: list[Scan]) -> list[int | None]:
    return [page.number for page in passage(scans, FIRST.id)]


def texts(scans: list[Scan]) -> list[str | None]:
    return [page.text for page in passage(scans, FIRST.id)]


@pytest.mark.requirement("SCAN-013")
@pytest.mark.requirement("SCAN-014")
def test_two_photos_of_a_page_number_are_one_page_and_the_last_counts() -> None:
    half_the_same = HALF + " " + prose("crow", 50, 100)
    scans = [scan(2, FIRST, (12, half_the_same)), scan(1, FIRST, (12, PAGE))]

    assert texts(scans) == [half_the_same]


@pytest.mark.requirement("SCAN-030")
@pytest.mark.parametrize(("shared", "pages"), [(22, 1), (21, 2)])
def test_one_number_on_two_pages_of_another_text_is_two_pages(shared: int, pages: int) -> None:
    """Of the 98 runs of three words, 22 words share 20 and 21 words share 19."""
    other = prose("fox", 0, shared) + " " + prose("crow", shared, 100)

    assert pages_read([scan(1, FIRST, (12, PAGE)), scan(2, FIRST, (12, other))], FIRST.id) == pages


@pytest.mark.requirement("SCAN-030")
@pytest.mark.parametrize(
    "seen",
    [{"legibility": "partly"}, {"legibility": "poor"}, {"framing": "partial"}, {"framing": None}],
)
def test_one_number_is_one_page_where_a_photo_may_show_other_words(
    seen: dict[str, str | None],
) -> None:
    first = scan(1, FIRST, (12, PAGE))
    bad = replace(first, pages=[replace(page, **seen) for page in first.pages])

    assert texts([bad, scan(2, FIRST, (12, OTHER))]) == [OTHER]


@pytest.mark.requirement("SCAN-030")
def test_one_number_is_one_page_where_both_texts_are_short() -> None:
    short, other = prose("owl", 0, 29), prose("fox", 0, 29)

    assert texts([scan(1, FIRST, (12, short)), scan(2, FIRST, (12, other))]) == [other]


@pytest.mark.requirement("SCAN-031")
@pytest.mark.parametrize(
    ("photos", "expected"),
    [
        ([[(15, "a")], [(18, "b")], [(18, "c"), (19, "d")]], [15, None, 18, 19]),
        ([[(17, "a")], [(18, "b")], [(18, "c")], [(20, "d")]], [17, 18, None, 20]),
        ([[(15, "a")], [(18, "b")], [(18, "c")], [(21, "d")]], [15, None, None, 21]),
        ([[(17, "a"), (18, "b")], [(18, "c"), (19, "d")]], [17, None, None, 19]),
        ([[(18, "c")], [(15, "a")], [(18, "b")], [(18, "c"), (19, "d")]], [15, None, 18, 19]),
    ],
    ids=["before the next", "after the one before", "neither fits", "both fit", "a facing page"],
)
def test_of_two_pages_with_one_number_the_one_that_fits_its_neighbour_keeps_it(
    photos: list[list[tuple[int, str]]], expected: list[int | None]
) -> None:
    scans = [
        scan(nth, FIRST, *[(number, prose(name, 0, 100)) for number, name in pages])
        for nth, pages in enumerate(photos, 1)
    ]

    assert numbers(scans) == expected
    assert words_read(scans, FIRST.id) == 100 * len(expected)


@pytest.mark.requirement("SCAN-013")
@pytest.mark.parametrize("retake_of", [None, ScanId(UUID(int=2))], ids=["added", "a retake"])
def test_a_page_whose_number_is_read_rightly_the_second_time_is_one_page(
    retake_of: ScanId | None,
) -> None:
    again = replace(scan(4, FIRST, (16, READ_AGAIN)), retake_of=retake_of)
    scans = [
        scan(1, FIRST, (15, prose("a", 0, 100))),
        scan(2, FIRST, (18, PAGE)),
        scan(3, FIRST, (18, OTHER), (19, prose("b", 0, 100))),
        again,
    ]

    assert numbers(scans) == [15, 16, 18, 19]
    assert texts(scans)[1] == READ_AGAIN


def test_a_number_that_fits_no_page_still_tells_how_far_a_reader_is() -> None:
    scans = [scan(1, FIRST, (15, "a")), scan(2, FIRST, (18, PAGE)), scan(3, FIRST, (18, OTHER))]

    assert numbers(scans) == [15, None, None]
    assert last_page(scans, FIRST.id) == 18


@pytest.mark.requirement("SCAN-013")
def test_a_photo_taken_again_replaces_one_of_two_pages_with_one_number() -> None:
    scans = [
        scan(1, FIRST, (18, PAGE)),
        scan(2, FIRST, (18, OTHER)),
        scan(3, FIRST, (18, READ_AGAIN)),
    ]

    assert texts(scans) == [READ_AGAIN, OTHER]


@pytest.mark.requirement("SCAN-013")
def test_a_page_seen_in_part_is_the_last_of_two_pages_with_one_number() -> None:
    third = scan(3, FIRST, (18, prose("owl", 0, 29)))
    part = replace(third, pages=[replace(page, framing="partial") for page in third.pages])
    scans = [scan(1, FIRST, (18, PAGE)), scan(2, FIRST, (18, OTHER)), part]

    assert texts(scans) == [PAGE, OTHER]


@pytest.mark.requirement("SCAN-013")
def test_two_readings_of_a_page_without_a_number_are_one_page() -> None:
    scans = [scan(1, FIRST, (None, PAGE)), scan(2, FIRST, (None, READ_AGAIN))]

    assert texts(scans) == [READ_AGAIN]


@pytest.mark.requirement("SCAN-013")
@pytest.mark.parametrize("numbered", [1, 2], ids=["the first photo", "the second photo"])
def test_a_page_whose_number_one_photo_lacks_is_one_page_with_that_number(numbered: int) -> None:
    scans = [
        scan(photo, FIRST, (12 if photo == numbered else None, text))
        for photo, text in [(1, PAGE), (2, READ_AGAIN)]
    ]

    assert [(page.number, page.text) for page in passage(scans, FIRST.id)] == [(12, READ_AGAIN)]


@pytest.mark.requirement("SCAN-013")
def test_a_part_of_a_page_and_the_whole_of_it_are_one_page() -> None:
    scans = [scan(1, FIRST, (None, HALF)), scan(2, FIRST, (None, PAGE))]

    assert texts(scans) == [PAGE]


@pytest.mark.requirement("SCAN-013")
def test_two_pages_of_one_photo_stay_two_pages() -> None:
    assert len(passage([scan(1, FIRST, (None, PAGE), (None, PAGE))], FIRST.id)) == 2


@pytest.mark.requirement("SCAN-013")
def test_two_page_numbers_stay_two_pages_whatever_they_hold() -> None:
    assert numbers([scan(1, FIRST, (12, PAGE)), scan(2, FIRST, (13, PAGE))]) == [12, 13]


@pytest.mark.requirement("SCAN-013")
def test_a_short_page_is_another_only_when_its_text_is_equal() -> None:
    short = prose("owl", 0, 29)
    scans = [
        scan(1, FIRST, (None, short)),
        scan(2, FIRST, (None, short + " owl29")),
        scan(3, FIRST, (None, short)),
    ]

    assert len(passage(scans, FIRST.id)) == 2


@pytest.mark.requirement("SCAN-013")
def test_pages_that_repeat_their_sentences_stay_apart() -> None:
    refrain = " The fox runs to the tree and the crow sings a song." * 4
    scans = [
        scan(1, FIRST, (None, prose("first", 0, 20) + refrain)),
        scan(2, FIRST, (None, prose("second", 0, 20) + refrain)),
    ]

    assert len(passage(scans, FIRST.id)) == 2


@pytest.mark.requirement("SCAN-014")
def test_a_removed_photo_leaves_the_earlier_photo_of_its_page() -> None:
    removed = replace(scan(2, FIRST, (12, OTHER)), pages=())

    assert texts([scan(1, FIRST, (12, PAGE)), removed]) == [PAGE]


@pytest.mark.requirement("SCAN-009")
def test_pages_are_in_the_order_of_their_numbers() -> None:
    scans = [scan(1, FIRST, (14, "c"), (15, "d")), scan(2, FIRST, (12, "a"), (13, "b"))]

    assert numbers(scans) == [12, 13, 14, 15]


@pytest.mark.requirement("SCAN-009")
@pytest.mark.parametrize(
    ("photos", "ordered"),
    [
        ([[(None, "new")], [(12, "a")], [(13, "b")]], ["new", "a", "b"]),
        ([[(12, "a")], [(None, "new")], [(13, "b")]], ["a", "new", "b"]),
        ([[(13, "b")], [(12, "a")], [(None, "new")]], ["a", "new", "b"]),
        ([[(20, "b")], [(None, "new"), (12, "a")]], ["new", "a", "b"]),
        ([[(20, "b")], [(12, "a"), (None, "new")]], ["a", "new", "b"]),
        ([[(None, "a")], [(None, "b")]], ["a", "b"]),
    ],
    ids=["first", "between", "last", "left of a number", "right of a number", "no number"],
)
def test_a_page_without_a_number_stays_beside_its_neighbour(
    photos: list[list[tuple[int | None, str]]], ordered: list[str]
) -> None:
    scans = [scan(index, FIRST, *pages) for index, pages in enumerate(photos, start=1)]

    assert texts(scans) == ordered


@pytest.mark.requirement("SCAN-009")
def test_a_page_photographed_again_keeps_its_place() -> None:
    scans = [
        scan(1, FIRST, (12, "a")),
        scan(2, FIRST, (13, PAGE)),
        scan(3, FIRST, (None, "new")),
        scan(4, FIRST, (14, "c")),
        scan(5, FIRST, (13, PAGE)),
    ]

    assert texts(scans) == ["a", PAGE, "new", "c"]


@pytest.mark.requirement("SCAN-009")
@pytest.mark.parametrize(
    "earlier",
    [
        [[(13, "b")]],
        [[(13, "b")], [(14, "c")]],
        [[(20, "d")], [(None, "new")]],
    ],
    ids=["its neighbour before", "also a later page", "both before"],
)
def test_a_page_stays_beside_a_neighbour_that_is_photographed_again(
    earlier: list[list[tuple[int | None, str]]],
) -> None:
    photos = [*earlier, [(None, "new"), (13, "b")]]
    scans = [scan(index, FIRST, *pages) for index, pages in enumerate(photos, start=1)]

    assert texts(scans)[:2] == ["new", "b"]


@pytest.mark.requirement("SCAN-002")
def test_pages_with_other_numbers_count_although_their_text_is_the_same() -> None:
    scans = [scan(1, FIRST, (4, PAGE)), scan(2, FIRST, (8, PAGE))]

    assert words_read(scans, FIRST.id) == 200


@pytest.mark.requirement("SCAN-013")
def test_a_page_without_a_number_takes_the_place_of_one_numbered_page_only() -> None:
    scans = [scan(1, FIRST, (4, PAGE)), scan(2, FIRST, (8, PAGE)), scan(3, FIRST, (None, PAGE))]

    assert numbers(scans) == [4, 8]


@pytest.mark.requirement("SCAN-002")
@pytest.mark.parametrize(
    ("number", "before", "after"),
    [
        (12, PAGE, PAGE),
        (None, PAGE, PAGE),
        (12, PAGE, READ_AGAIN),
        (None, PAGE, READ_AGAIN),
        (12, HALF, REST),
        (12, HALF, PAGE),
        (12, PAGE, HALF),
    ],
    ids=[
        "with a number",
        "without a number",
        "read differently",
        "read differently without a number",
        "one half and then the other",
        "a half and then the whole",
        "the whole and then a half",
    ],
)
def test_a_page_counts_in_full_in_each_session_that_holds_it(
    number: int | None, before: str, after: str
) -> None:
    scans = [scan(1, FIRST, (number, before)), scan(2, SECOND, (number, after))]

    assert read_count(scans, FIRST.id) == ReadCount(words=len(before.split()), pages=1)
    assert read_count(scans, SECOND.id) == ReadCount(words=len(after.split()), pages=1)


@pytest.mark.requirement("SCAN-002")
@pytest.mark.parametrize(
    "other",
    [FIRST, unfinished(FIRST), session(1, written_after=3 * DAY), session(3)],
    ids=["handed in before", "unfinished", "handed in late", "handed in after"],
)
def test_another_session_changes_no_count(other: AwaitingSummary | Completed) -> None:
    own = [scan(1, SECOND, (7, "a b"), (8, "c")), scan(2, SECOND, (None, PAGE))]
    others = [scan(3, other, (7, "a b"), (9, "d")), scan(4, other, (None, PAGE))]

    assert read_count([*others, *own], SECOND.id) == ReadCount(words=103, pages=3)


@pytest.mark.requirement("SCAN-002")
@pytest.mark.parametrize("number", [12, None], ids=["with a number", "without a number"])
def test_a_page_whose_text_is_absent_counts_in_its_session_and_in_a_later_one(
    number: int | None,
) -> None:
    stored = scan(1, FIRST, (number, PAGE))
    stored = replace(stored, pages=tuple(replace(page, text=None) for page in stored.pages))
    scans = [stored, scan(2, SECOND, (number, PAGE))]

    assert words_read(scans, FIRST.id) == 100
    assert words_read(scans, SECOND.id) == 100


@pytest.mark.requirement("SCAN-002")
def test_two_equal_pages_of_one_photo_both_count() -> None:
    scans = [scan(1, FIRST, (None, "run fox run"), (None, "run fox run"))]

    assert words_read(scans, FIRST.id) == 6
    assert pages_read(scans, FIRST.id) == 2


@pytest.mark.requirement("SCAN-013")
def test_the_shorter_page_is_the_one_with_fewer_words() -> None:
    refrain = " ".join(["the fox runs to the tree and the crow sings a song"] * 8)
    other = prose("owl", 0, 40) + " " + " ".join(refrain.split()[:24])
    scans = [scan(1, FIRST, (None, refrain)), scan(2, FIRST, (None, other))]

    assert len(passage(scans, FIRST.id)) == 2


@pytest.mark.requirement("SCAN-002")
def test_the_words_of_a_session_are_those_of_its_pages() -> None:
    scans = [scan(1, FIRST, (1, "one two three"), (2, "four five")), scan(2, FIRST, (3, "six"))]

    assert words_read(scans, FIRST.id) == 6


@pytest.mark.requirement("SCAN-002")
def test_a_page_number_counts_once_in_a_session() -> None:
    scans = [scan(1, FIRST, (1, "one two")), scan(2, FIRST, (1, "one two"), (2, "three"))]

    assert words_read(scans, FIRST.id) == 3


@pytest.mark.requirement("SCAN-002")
def test_pages_without_a_number_count_unless_the_session_has_the_same_text() -> None:
    scans = [
        scan(1, FIRST, (None, "a b"), (None, "c d e")),
        scan(2, FIRST, (None, "a b")),
    ]

    assert words_read(scans, FIRST.id) == 5


@pytest.mark.requirement("SCAN-002")
def test_a_page_photographed_again_in_its_session_counts_as_last_read() -> None:
    scans = [scan(1, FIRST, (12, "cut off")), scan(2, FIRST, (12, "the whole of the page"))]

    assert words_read(scans, FIRST.id) == 5


@pytest.mark.requirement("SCAN-002")
@pytest.mark.requirement("SCAN-014")
def test_two_readings_of_a_page_in_one_session_count_once() -> None:
    scans = [scan(1, FIRST, (None, PAGE)), scan(2, FIRST, (None, READ_AGAIN))]

    assert words_read(scans, FIRST.id) == 100
    assert pages_read(scans, FIRST.id) == 1


def test_a_session_without_a_scan_has_no_word() -> None:
    assert words_read([], FIRST.id) == 0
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
