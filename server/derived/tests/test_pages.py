from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest

from dogear_derived.reading import last_page, passage, read_count, words_per_minute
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


def words_read(scans: list[Scan], finishes: list[datetime], of: ReadingSessionId) -> int:
    return read_count(scans, finishes, of).words


def pages_read(scans: list[Scan], finishes: list[datetime], of: ReadingSessionId) -> int:
    return read_count(scans, finishes, of).pages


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
    scans = [scan(2, FIRST, (12, OTHER)), scan(1, FIRST, (12, PAGE))]

    assert texts(scans) == [OTHER]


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
@pytest.mark.parametrize("of", [FIRST, SECOND], ids=["one session", "two sessions"])
def test_pages_with_other_numbers_count_although_their_text_is_the_same(
    of: Completed,
) -> None:
    scans = [scan(1, FIRST, (4, PAGE)), scan(2, of, (8, PAGE))]

    assert words_read(scans, [], FIRST.id) + words_read(scans, [], SECOND.id) == 200


@pytest.mark.requirement("SCAN-013")
def test_a_page_without_a_number_takes_the_place_of_one_numbered_page_only() -> None:
    scans = [scan(1, FIRST, (4, PAGE)), scan(2, FIRST, (8, PAGE)), scan(3, FIRST, (None, PAGE))]

    assert numbers(scans) == [4, 8]


@pytest.mark.requirement("SCAN-002")
@pytest.mark.parametrize("length", [10, 25])
def test_a_short_page_read_again_and_differently_does_not_count(length: int) -> None:
    page = prose("owl", 0, length)
    scans = [
        scan(1, FIRST, (12, page)),
        scan(2, SECOND, (12, page.replace("owl4 ", "awl4 "))),
    ]

    assert words_read(scans, [], SECOND.id) == 0


@pytest.mark.requirement("SCAN-002")
def test_the_short_rest_of_a_page_counts() -> None:
    scans = [scan(1, FIRST, (12, HALF)), scan(2, SECOND, (12, prose("fox", 50, 60)))]

    assert words_read(scans, [], SECOND.id) == 10


@pytest.mark.requirement("SCAN-002")
def test_the_short_rest_counts_although_it_starts_before_the_end_of_what_was_read() -> None:
    scans = [scan(1, FIRST, (12, HALF)), scan(2, SECOND, (12, prose("fox", 47, 75)))]

    assert words_read(scans, [], SECOND.id) == 25


@pytest.mark.requirement("SCAN-002")
def test_a_rest_under_a_fifth_of_the_page_counts() -> None:
    scans = [scan(1, FIRST, (12, prose("fox", 0, 85))), scan(2, SECOND, (12, PAGE))]

    assert words_read(scans, [], SECOND.id) == 15
    assert pages_read(scans, [], SECOND.id) == 1


@pytest.mark.requirement("SCAN-002")
def test_two_equal_pages_of_one_photo_both_count() -> None:
    scans = [scan(1, FIRST, (None, "run fox run"), (None, "run fox run"))]

    assert words_read(scans, [], FIRST.id) == 6
    assert pages_read(scans, [], FIRST.id) == 2


@pytest.mark.requirement("SCAN-002")
def test_a_photo_of_an_earlier_session_that_arrives_after_the_finish_counts_before_it() -> None:
    finished = [FIRST.stopped_at + timedelta(hours=1)]
    late = replace(scan(1, FIRST, (7, "a b")), taken_at=finished[0] + DAY)
    scans = [late, scan(2, SECOND, (7, "a b"))]

    assert words_read(scans, finished, FIRST.id) == 2
    assert words_read(scans, finished, SECOND.id) == 2


@pytest.mark.requirement("SCAN-013")
def test_the_shorter_page_is_the_one_with_fewer_words() -> None:
    refrain = " ".join(["the fox runs to the tree and the crow sings a song"] * 8)
    other = prose("owl", 0, 40) + " " + " ".join(refrain.split()[:24])
    scans = [scan(1, FIRST, (None, refrain)), scan(2, FIRST, (None, other))]

    assert len(passage(scans, FIRST.id)) == 2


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
def test_an_unfinished_session_takes_no_words_from_another_and_counts_its_own_new_ones() -> None:
    scans = [scan(1, unfinished(FIRST), (7, "a b"), (8, "c")), scan(2, SECOND, (7, "a b"))]

    assert words_read(scans, [], SECOND.id) == 2
    assert words_read(scans, [], FIRST.id) == 1


@pytest.mark.requirement("SCAN-002")
def test_two_unfinished_sessions_take_no_words_from_each_other() -> None:
    scans = [
        scan(1, unfinished(FIRST), (7, "a b")),
        scan(2, unfinished(SECOND), (7, "a b")),
    ]

    assert words_read(scans, [], FIRST.id) == 2
    assert words_read(scans, [], SECOND.id) == 2


@pytest.mark.requirement("SCAN-002")
def test_a_session_handed_in_late_leaves_the_count_of_the_one_before_it() -> None:
    late = session(1, written_after=3 * DAY)
    scans = [scan(1, late, (7, "a b"), (8, "c")), scan(2, SECOND, (7, "a b"))]

    assert words_read(scans, [], SECOND.id) == 2
    assert words_read(scans, [], late.id) == 1


@pytest.mark.requirement("SCAN-002")
@pytest.mark.parametrize("number", [7, None], ids=["with a number", "without a number"])
def test_a_photo_that_arrives_late_counts_only_what_no_session_counted_meanwhile(
    number: int | None,
) -> None:
    arrived = SECOND.summary.written_at + DAY
    late = replace(scan(2, FIRST, (number, "a b"), (9, "d")), handed_in_at=arrived)
    scans = [scan(1, FIRST, (8, "c")), late, scan(3, SECOND, (number, "a b"), (8, "c"))]

    assert words_read(scans, [], SECOND.id) == 2
    assert words_read(scans, [], FIRST.id) == 2


@pytest.mark.requirement("SCAN-002")
def test_a_page_photographed_again_after_a_later_session_still_counts() -> None:
    again = replace(scan(2, FIRST, (7, "a b")), handed_in_at=SECOND.summary.written_at + DAY)
    scans = [scan(1, FIRST, (7, "a b")), again, scan(3, SECOND, (7, "a b"))]

    assert words_read(scans, [], FIRST.id) == 2
    assert words_read(scans, [], SECOND.id) == 0


@pytest.mark.requirement("SCAN-002")
@pytest.mark.parametrize("is_handed_in", [True, False], ids=["handed in", "unfinished"])
def test_a_session_stopped_before_the_finish_belongs_to_the_reading_before_it(
    *, is_handed_in: bool
) -> None:
    late = session(1, written_after=3 * DAY)
    finished = [late.stopped_at + timedelta(hours=1)]
    of = late if is_handed_in else unfinished(late)
    scans = [scan(1, of, (7, "a b")), scan(2, SECOND, (7, "a b"))]

    assert words_read(scans, finished, late.id) == 2
    assert words_read(scans, finished, SECOND.id) == 2


@pytest.mark.requirement("SCAN-002")
def test_of_two_sessions_handed_in_at_one_moment_one_counts_a_page() -> None:
    first = session(1, written_after=DAY)
    scans = [scan(1, first, (7, "a b")), scan(2, SECOND, (7, "a b"))]

    assert first.summary.written_at == SECOND.summary.written_at
    assert words_read(scans, [], first.id) == 2
    assert words_read(scans, [], SECOND.id) == 0


@pytest.mark.requirement("SCAN-002")
def test_pages_without_a_number_count_unless_the_session_has_the_same_text() -> None:
    scans = [
        scan(1, FIRST, (None, "a b"), (None, "c d e")),
        scan(2, FIRST, (None, "a b")),
        scan(3, SECOND, (None, "a b")),
    ]

    assert words_read(scans, [], FIRST.id) == 5
    assert words_read(scans, [], SECOND.id) == 0


@pytest.mark.requirement("SCAN-002")
def test_a_page_photographed_again_in_its_session_counts_as_last_read() -> None:
    scans = [scan(1, FIRST, (12, "cut off")), scan(2, FIRST, (12, "the whole of the page"))]

    assert words_read(scans, [], FIRST.id) == 5


@pytest.mark.requirement("SCAN-002")
@pytest.mark.parametrize("number", [12, None], ids=["numbered", "without a number"])
def test_the_rest_of_a_page_counts_in_a_later_session(number: int | None) -> None:
    scans = [scan(1, FIRST, (12, HALF)), scan(2, SECOND, (number, REST))]

    assert words_read(scans, [], SECOND.id) == 50
    assert pages_read(scans, [], SECOND.id) == 1


@pytest.mark.requirement("SCAN-002")
@pytest.mark.parametrize("number", [12, None], ids=["numbered", "without a number"])
def test_the_whole_of_a_page_adds_what_was_not_counted_of_it(number: int | None) -> None:
    scans = [scan(1, FIRST, (number, HALF)), scan(2, SECOND, (number, PAGE))]

    assert words_read(scans, [], SECOND.id) == 50


@pytest.mark.requirement("SCAN-002")
@pytest.mark.parametrize(
    "again", [PAGE, READ_AGAIN, HALF], ids=["same text", "read differently", "a part of it"]
)
def test_a_page_read_again_in_a_later_session_does_not_count(again: str) -> None:
    scans = [scan(1, FIRST, (None, PAGE)), scan(2, SECOND, (None, again))]

    assert words_read(scans, [], SECOND.id) == 0
    assert pages_read(scans, [], SECOND.id) == 0


@pytest.mark.requirement("SCAN-002")
@pytest.mark.parametrize(
    ("number", "again", "counted"),
    [(12, READ_AGAIN, 0), (None, PAGE, 0), (None, READ_AGAIN, 100)],
    ids=["numbered", "same text", "read differently without a number"],
)
def test_a_page_without_its_text_is_known_by_its_number_or_equal_text(
    number: int | None, again: str, counted: int
) -> None:
    first = scan(1, FIRST, (number, PAGE))
    first = replace(first, pages=tuple(replace(page, text=None) for page in first.pages))
    scans = [first, scan(2, SECOND, (number, again))]

    assert words_read(scans, [], FIRST.id) == 100
    assert words_read(scans, [], SECOND.id) == counted


@pytest.mark.requirement("SCAN-002")
@pytest.mark.requirement("SCAN-014")
def test_two_readings_of_a_page_in_one_session_count_once() -> None:
    scans = [scan(1, FIRST, (None, PAGE)), scan(2, FIRST, (None, READ_AGAIN))]

    assert words_read(scans, [], FIRST.id) == 100
    assert pages_read(scans, [], FIRST.id) == 1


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
