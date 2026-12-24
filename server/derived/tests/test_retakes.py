"""Which photo of a page counts, and which photos are better taken again."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from itertools import permutations
from uuid import UUID

import pytest

from dogear_derived.reading import (
    PhotoToRetake,
    last_page,
    passage,
    photos_not_used,
    photos_to_retake,
    read_count,
)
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
OTHER_SESSION = replace(SESSION, id=ReadingSessionId(UUID(int=2)))


def prose(name: str, stop: int = 100) -> str:
    """The words of an invented page, each with runs of its own."""
    return " ".join(f"{name}{index}" for index in range(stop))


FOX, CROW, OWL = prose("fox"), prose("crow"), prose("owl")
# What a model makes up on a blurred photo shares nothing with the page.
INVENTED, INVENTED_TOO = prose("mist", 40), prose("haze", 40)


def page(
    number: int | None, text: str, framing: Framing = "whole", legibility: Legibility = "clear"
) -> ReadPage:
    return ReadPage(number=number, text=text, framing=framing, legibility=legibility)


def clipped(number: int | None, text: str) -> ReadPage:
    return page(number, text, framing="clipped")


def poor(number: int | None, text: str) -> ReadPage:
    return page(number, text, legibility="poor")


def partial(number: int | None, text: str) -> ReadPage:
    return page(number, text, framing="partial")


def photo(
    number: int, *pages: ReadPage, of: int | None = None, session: AwaitingSummary = SESSION
) -> Scan:
    """Photo `number` of a session, taken in that order, as a retake of photo `of`."""
    taken_at = STOPPED + timedelta(seconds=number)
    scanned = new_scan(ScanId(UUID(int=number)), session, pages, "a-model", taken_at)
    assert isinstance(scanned, Scan)
    return replace(scanned, retake_of=None if of is None else ScanId(UUID(int=of)))


def shown(*scans: Scan) -> list[tuple[int | None, str | None]]:
    return [(each.number, each.text) for each in passage(scans, SESSION.id)]


def marked(*scans: Scan) -> list[tuple[int, str]]:
    return [(each.scan.int, each.reason) for each in photos_to_retake(scans, SESSION.id)]


def unused(*scans: Scan) -> list[int]:
    return [scan.int for scan in photos_not_used(scans, SESSION.id)]


def removed(scan: Scan) -> Scan:
    return replace(scan, pages=())


@pytest.mark.requirement("SCAN-014")
@pytest.mark.parametrize(
    ("first", "second", "standing"),
    [
        (clipped(12, FOX), page(12, CROW), CROW),
        (page(12, FOX), clipped(12, CROW), FOX),
        (page(12, FOX), poor(12, CROW), FOX),
        (partial(12, FOX), clipped(12, CROW), FOX),
        (page(12, FOX, legibility="partly"), poor(12, CROW), FOX),
        (page(12, FOX), page(12, CROW, legibility="partly"), FOX),
        (page(12, FOX, legibility="partly"), page(12, CROW), CROW),
        (page(12, FOX, legibility="partly"), page(12, CROW, legibility="partly"), CROW),
        (clipped(12, FOX), poor(12, CROW), FOX),
        (poor(12, FOX), clipped(12, CROW), CROW),
        (poor(12, FOX), page(12, CROW, "clipped", "poor"), CROW),
        (page(12, FOX), partial(12, CROW), FOX),
        (partial(12, FOX), page(12, CROW), CROW),
        (page(12, FOX), page(12, FOX + " " + CROW), FOX + " " + CROW),
    ],
    ids=[
        "good after clipped",
        "clipped after good",
        "poor after good",
        "clipped after partial",
        "poor after partly",
        "partly after clear",
        "clear after partly",
        "partly after partly",
        "poor after clipped",
        "clipped after poor",
        "poor after poor",
        "partial after whole",
        "whole after partial",
        "good after good",
    ],
)
def test_the_last_photo_of_a_page_stands_unless_an_earlier_one_is_better(
    first: ReadPage, second: ReadPage, standing: str
) -> None:
    assert shown(photo(1, first), photo(2, second)) == [(12, standing)]


@pytest.mark.requirement("SCAN-014")
@pytest.mark.parametrize("legibility", ["clear", "partly"])
@pytest.mark.parametrize("framing", ["clipped", "partial"])
def test_of_two_photos_that_cut_a_page_off_the_one_with_more_words_stands(
    framing: Framing, legibility: Legibility
) -> None:
    longer = page(12, prose("fox", 90), framing, legibility)
    shorter = page(12, prose("fox", 60), framing, legibility)

    assert shown(photo(1, longer), photo(2, shorter)) == [(12, longer.text)]
    assert shown(photo(1, shorter), photo(2, longer)) == [(12, longer.text)]
    assert marked(photo(1, longer), photo(2, shorter)) == marked(photo(1, longer))
    # What a model makes up can be long, so an unreadable text is not preferred for its length.
    invented = page(12, INVENTED, "clipped", "poor")
    assert shown(photo(1, invented), photo(2, clipped(12, "a fox"))) == [(12, "a fox")]
    # Nor is one that is partly legible preferred to a clear one.
    unclear = page(12, prose("fox", 90), framing, "partly")
    clear = page(12, prose("fox", 60), framing)
    assert shown(photo(1, unclear), photo(2, clear)) == [(12, clear.text)]


@pytest.mark.requirement("SCAN-014")
def test_the_order_of_the_photos_does_not_change_which_one_is_best() -> None:
    kinds = [
        clipped(12, prose("fox", 90)),
        clipped(12, prose("fox", 60)),
        page(12, prose("fox", 80), "clipped", "partly"),
        poor(12, INVENTED),
        partial(12, prose("fox", 50)),
        partial(12, prose("fox", 40)),
        page(12, prose("fox", 95), legibility="partly"),
    ]
    for three in permutations(kinds, 3):
        best = {
            shown(*(photo(nth, each) for nth, each in enumerate(order, 1)))[0]
            for order in permutations(three)
        }
        assert len(best) == 1


@pytest.mark.requirement("SCAN-024")
def test_a_photo_that_gives_the_passage_no_page_is_not_used() -> None:
    far = photo(2, poor(12, INVENTED), poor(13, INVENTED_TOO))
    close = photo(1, page(12, FOX), page(13, CROW))

    assert unused(close, far) == [2]
    assert unused(removed(close), far) == []
    # One page of it counts.
    assert unused(photo(1, page(12, FOX)), far) == []
    assert unused(far, photo(3, page(12, FOX), page(13, CROW))) == [2]


@pytest.mark.requirement("SCAN-024")
def test_a_removed_photo_or_one_of_another_reading_session_is_not_named_as_not_used() -> None:
    good = photo(1, page(12, FOX))
    elsewhere = photo(3, page(12, FOX), session=OTHER_SESSION)

    assert unused(good, removed(photo(2, page(13, CROW))), elsewhere) == []


@pytest.mark.requirement("SCAN-014")
def test_a_page_of_an_earlier_version_counts_as_good() -> None:
    old = photo(1, page(12, FOX))
    unjudged = replace(old, pages=[replace(old.pages[0], framing=None, legibility=None)])

    assert shown(unjudged, photo(2, clipped(12, CROW))) == [(12, FOX)]
    assert marked(unjudged) == []


@pytest.mark.requirement("SCAN-014")
def test_the_photo_that_stands_takes_a_number_that_only_the_other_shows() -> None:
    assert shown(photo(1, page(None, FOX)), photo(2, clipped(12, FOX))) == [(12, FOX)]
    assert shown(photo(1, clipped(12, FOX)), photo(2, page(None, FOX))) == [(12, FOX)]


@pytest.mark.requirement("SCAN-014")
def test_the_count_follows_the_photo_that_stands() -> None:
    scans = [photo(1, page(12, FOX)), photo(2, clipped(12, prose("fox", 30)))]

    assert read_count(scans, SESSION.id).words == 100
    assert read_count(scans, SESSION.id).pages == 1


@pytest.mark.requirement("SCAN-022")
@pytest.mark.parametrize("number", [None, 409], ids=["no number", "a wrong number"])
def test_a_retake_takes_the_place_of_a_page_that_it_cannot_be_matched_with(
    number: int | None,
) -> None:
    scans = [photo(1, poor(number, INVENTED)), photo(2, page(12, FOX), of=1)]

    assert shown(*scans) == [(12, FOX)]
    assert marked(*scans) == []
    assert last_page(scans, SESSION.id) == 12
    # Without the link they are two pages.
    assert len(shown(scans[0], replace(scans[1], retake_of=None))) == 2


@pytest.mark.requirement("SCAN-022")
def test_one_retake_repairs_both_pages_of_a_photo() -> None:
    bad = photo(1, poor(409, INVENTED), poor(430, INVENTED_TOO))
    retake = photo(2, page(12, FOX), page(13, CROW), of=1)

    assert shown(bad, retake) == [(12, FOX), (13, CROW)]
    assert marked(bad, retake) == []


@pytest.mark.requirement("SCAN-022")
@pytest.mark.parametrize("order", [(12, 13), (13, 12)], ids=["left first", "right first"])
def test_two_retakes_repair_one_page_each(order: tuple[int, int]) -> None:
    text = {12: FOX, 13: CROW}
    bad = photo(1, poor(None, INVENTED), poor(None, INVENTED_TOO))
    one, other = (
        photo(nth, page(number, text[number]), of=1) for nth, number in enumerate(order, 2)
    )

    assert marked(bad, one) == [(1, "unreadable")]
    assert shown(bad, one, other) == [(12, FOX), (13, CROW)]
    assert marked(bad, one, other) == []


@pytest.mark.requirement("SCAN-022")
def test_a_retake_leaves_the_good_page_of_the_photo() -> None:
    old = photo(1, page(12, FOX), poor(None, INVENTED))

    assert shown(old, photo(2, page(13, CROW), of=1)) == [(12, FOX), (13, CROW)]
    assert shown(old, photo(2, page(12, FOX), page(13, CROW), of=1)) == [(12, FOX), (13, CROW)]


@pytest.mark.requirement("SCAN-022")
def test_a_retake_takes_the_place_of_the_worst_page_first() -> None:
    """A page that was read in part keeps its place while another is cut off."""
    old = photo(1, partial(None, FOX), clipped(None, prose("crow", 20)))

    assert shown(old, photo(2, page(13, CROW), of=1)) == [(None, FOX), (13, CROW)]


@pytest.mark.requirement("SCAN-022")
def test_a_retake_spares_a_page_of_another_number_where_it_can() -> None:
    old = photo(1, clipped(12, FOX), clipped(None, prose("crow", 20)))

    assert shown(old, photo(2, page(13, CROW), of=1)) == [(12, FOX), (13, CROW)]


@pytest.mark.requirement("SCAN-022")
def test_a_retake_that_shows_a_page_already_there_replaces_no_other() -> None:
    scans = [photo(1, page(12, FOX)), photo(2, poor(None, INVENTED)), photo(3, page(12, FOX), of=2)]

    assert [text for _, text in shown(*scans)] == [FOX, INVENTED]
    assert marked(*scans) == [(2, "unreadable")]


@pytest.mark.requirement("SCAN-022")
@pytest.mark.requirement("SCAN-019")
def test_a_bad_retake_carries_the_mark_and_can_be_taken_again() -> None:
    bad = photo(1, poor(None, INVENTED))
    worse = photo(2, clipped(None, INVENTED_TOO), of=1)

    assert marked(bad, worse) == [(2, "cut_off")]
    assert shown(bad, worse, photo(3, page(12, FOX), of=2)) == [(12, FOX)]


@pytest.mark.requirement("SCAN-022")
@pytest.mark.requirement("SCAN-019")
def test_a_removed_retake_brings_the_page_and_its_mark_back() -> None:
    bad = photo(1, poor(None, INVENTED))

    assert shown(bad, removed(photo(2, page(12, FOX), of=1))) == [(None, INVENTED)]
    assert marked(bad, removed(photo(2, page(12, FOX), of=1))) == [(1, "unreadable")]


@pytest.mark.requirement("SCAN-023")
def test_a_retake_of_a_removed_retake_repairs_the_photo_before_it() -> None:
    bad = photo(1, poor(None, INVENTED))
    useless = photo(2, clipped(None, INVENTED_TOO), of=1)
    good = photo(3, page(12, FOX), of=2)

    assert shown(bad, removed(useless), good) == [(12, FOX)]
    assert marked(bad, removed(useless), good) == []
    # A chain without an end names no photo.
    circle = removed(replace(useless, retake_of=useless.id))
    assert shown(bad, circle, good) == [(None, INVENTED), (12, FOX)]


@pytest.mark.requirement("SCAN-022")
def test_a_retake_spares_a_page_that_is_not_marked() -> None:
    """A page read in part at an end of the passage is as it should be."""
    beside_poor = photo(1, partial(12, FOX), poor(None, INVENTED))
    neighbour = photo(2, clipped(None, OWL), page(13, CROW), of=1)
    assert (12, FOX) in shown(beside_poor, neighbour)
    assert (13, CROW) in shown(beside_poor, neighbour)

    beside_clipped = photo(1, partial(12, FOX), clipped(13, prose("crow", 40)))
    next_spread = photo(2, page(14, OWL), page(15, CROW), of=1)
    assert shown(beside_clipped, next_spread) == [(12, FOX), (14, OWL), (15, CROW)]


@pytest.mark.requirement("SCAN-022")
def test_a_few_words_beside_a_retake_replace_no_good_page() -> None:
    old = photo(1, page(12, FOX), poor(None, INVENTED))
    retake = photo(2, page(None, "a few words of it"), page(13, CROW), of=1)

    assert (12, FOX) in shown(old, retake)
    assert unused(old, retake) == []


@pytest.mark.requirement("SCAN-022")
def test_a_partial_page_in_the_middle_gives_way_to_its_retake() -> None:
    around = [photo(1, page(12, FOX)), photo(3, page(14, OWL))]
    middle = photo(2, partial(13, INVENTED))

    assert shown(*around, middle, photo(4, page(None, CROW), of=2)) == [
        (12, FOX),
        (13, CROW),
        (14, OWL),
    ]


@pytest.mark.requirement("SCAN-022")
def test_the_number_of_an_unreadable_page_is_not_passed_on() -> None:
    one = [photo(1, poor(409, INVENTED)), photo(2, page(None, FOX), of=1)]
    assert shown(*one) == [(None, FOX)]
    assert last_page(one, SESSION.id) is None

    two = [
        photo(1, poor(409, INVENTED), poor(None, INVENTED_TOO)),
        photo(2, page(None, FOX), page(13, CROW), of=1),
    ]
    assert shown(*two) == [(None, FOX), (13, CROW)]
    assert last_page(two, SESSION.id) == 13


@pytest.mark.requirement("SCAN-022")
@pytest.mark.parametrize("framing", ["partial", "whole"])
def test_short_pages_of_a_retake_keep_their_places(framing: Framing) -> None:
    """A short text cannot be compared, so the place on the photo tells the pages apart."""
    old = photo(1, page(None, "the fox sang", framing), clipped(None, "the crow"))
    retake = photo(2, page(None, "the fox sang loud"), page(None, "the crow flew off"), of=1)

    assert shown(old, retake) == [(None, "the fox sang loud"), (None, "the crow flew off")]
    assert marked(old, retake) == []


@pytest.mark.requirement("SCAN-022")
def test_a_retake_of_a_photo_that_is_not_there_is_an_ordinary_photo() -> None:
    retake = photo(3, page(12, FOX), of=1)
    elsewhere = photo(1, poor(None, INVENTED), session=OTHER_SESSION)
    neighbour = photo(2, poor(None, INVENTED_TOO))

    for scans in (
        [retake],
        [removed(photo(1, poor(None, INVENTED))), retake],
        [elsewhere, retake],
    ):
        assert shown(*scans) == [(12, FOX)]
    assert len(shown(elsewhere, neighbour, retake)) == 2


@pytest.mark.requirement("SCAN-019")
@pytest.mark.parametrize(
    ("middle", "reason"),
    [
        (page(13, CROW), None),
        (page(13, CROW, legibility="partly"), "unreadable"),
        (clipped(13, CROW), "cut_off"),
        (partial(13, CROW), "cut_off"),
        (poor(13, CROW), "unreadable"),
        (page(13, CROW, "clipped", "poor"), "unreadable"),
    ],
)
def test_a_photo_with_a_bad_page_is_named_with_the_reason(
    middle: ReadPage, reason: str | None
) -> None:
    scans = [photo(1, page(12, FOX)), photo(2, middle), photo(3, page(14, OWL))]

    assert marked(*scans) == ([] if reason is None else [(2, reason)])


@pytest.mark.requirement("SCAN-019")
def test_a_partial_page_is_named_only_in_the_middle_of_a_passage() -> None:
    assert marked(photo(1, partial(12, FOX))) == []
    ends = [photo(1, partial(12, FOX)), photo(2, page(13, CROW)), photo(3, partial(14, OWL))]
    assert marked(*ends) == []
    # By the place in the book, not by the order of the photos.
    assert marked(
        photo(1, partial(13, CROW)), photo(2, page(12, FOX)), photo(3, page(14, OWL))
    ) == [(1, "cut_off")]


@pytest.mark.requirement("SCAN-019")
def test_a_clipped_page_is_named_at_both_ends_of_a_passage() -> None:
    scans = [photo(1, clipped(12, FOX)), photo(2, clipped(13, CROW))]

    assert marked(*scans) == [(1, "cut_off"), (2, "cut_off")]


@pytest.mark.requirement("SCAN-019")
def test_a_photo_with_two_bad_pages_is_named_once() -> None:
    both = photo(1, clipped(12, FOX), poor(13, CROW))

    assert photos_to_retake([both], SESSION.id) == [
        PhotoToRetake(scan=both.id, reason="unreadable")
    ]


@pytest.mark.requirement("SCAN-019")
def test_a_good_photo_of_the_page_ends_the_mark_without_a_link() -> None:
    assert marked(photo(1, clipped(12, FOX)), photo(2, page(12, FOX))) == []


@pytest.mark.requirement("SCAN-019")
def test_a_photo_of_another_reading_session_is_not_named() -> None:
    assert marked(photo(1, poor(12, FOX), session=OTHER_SESSION)) == []
