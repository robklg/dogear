"""Which photo of a page counts, and which photos are better taken again."""

from collections.abc import Sequence
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from itertools import permutations, product
from uuid import UUID

import pytest
from hypothesis import given as given_sets
from hypothesis import settings
from hypothesis import strategies as st

from dogear_derived.reading import (
    PageOfPhoto,
    PhotoToRetake,
    RetakeReason,
    last_page,
    pages_of_photos,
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


FOX, CROW, OWL, HEN = prose("fox"), prose("crow"), prose("owl"), prose("hen")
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


def given(number: int | None, reason: RetakeReason | None = None) -> PageOfPhoto:
    return PageOfPhoto(is_given=True, number=number, reason=reason)


def not_given(number: int | None) -> PageOfPhoto:
    return PageOfPhoto(is_given=False, number=number, reason=None)


def gives(*scans: Scan) -> list[tuple[int, list[PageOfPhoto]]]:
    """What each photo gives, which agrees with the photos that are marked and not used."""
    found = [(each.scan.int, list(each.pages)) for each in pages_of_photos(scans, SESSION.id)]
    with_reason = {scan for scan, pages in found if any(page.reason for page in pages)}
    assert with_reason == {scan for scan, _ in marked(*scans)}
    without_page = [scan for scan, pages in found if not any(page.is_given for page in pages)]
    assert sorted(without_page) == sorted(unused(*scans))
    return found


@pytest.mark.requirement("SCAN-045")
def test_a_photo_of_two_good_pages_gives_both() -> None:
    assert gives(photo(1, page(12, FOX), page(13, CROW))) == [(1, [given(12), given(13)])]


@pytest.mark.requirement("SCAN-045")
@pytest.mark.parametrize("order", list(permutations((1, 2, 3))))
def test_of_three_photos_of_a_spread_each_tells_which_page_it_gives(
    order: tuple[int, int, int],
) -> None:
    spreads = {
        1: (clipped(12, FOX), clipped(13, CROW)),
        2: (page(12, FOX), page(13, CROW, legibility="partly")),
        3: (partial(12, FOX), partial(13, CROW)),
    }
    scans = [photo(taken, *spreads[which]) for taken, which in enumerate(order, 1)]

    found = {order[taken - 1]: pages for taken, pages in gives(*scans)}

    assert found == {
        1: [not_given(12), not_given(13)],
        2: [given(12), not_given(13)],
        3: [not_given(12), given(13)],
    }
    assert [taken for taken, _ in gives(*scans)] == [1, 2, 3]


@pytest.mark.requirement("SCAN-045")
def test_each_page_of_a_photo_has_its_own_reason_to_be_taken_again() -> None:
    assert gives(photo(1, page(12, FOX), clipped(13, CROW))) == [
        (1, [given(12), given(13, "cut_off")])
    ]
    assert gives(photo(1, clipped(12, FOX), poor(13, CROW))) == [
        (1, [given(12, "cut_off"), given(13, "unreadable")])
    ]


@pytest.mark.requirement("SCAN-045")
def test_a_partial_page_has_a_reason_only_in_the_middle_of_a_passage() -> None:
    middle = photo(2, partial(13, CROW))

    assert gives(photo(1, page(12, FOX)), middle) == [(1, [given(12)]), (2, [given(13)])]
    assert gives(photo(1, page(12, FOX)), middle, photo(3, page(14, OWL))) == [
        (1, [given(12)]),
        (2, [given(13, "cut_off")]),
        (3, [given(14)]),
    ]


@pytest.mark.requirement("SCAN-045")
def test_a_page_without_a_printed_number_has_the_number_of_the_passage() -> None:
    assert gives(photo(1, page(12, FOX)), photo(2, page(None, FOX))) == [
        (1, [not_given(12)]),
        (2, [given(12)]),
    ]


@pytest.mark.requirement("SCAN-045")
def test_a_page_that_another_photo_gives_has_the_number_of_the_passage_and_not_a_misread_one() -> (
    None
):
    misread = photo(1, page(12, FOX), poor(18, INVENTED))

    assert gives(misread, photo(2, page(13, CROW), of=1)) == [
        (1, [given(12), not_given(13)]),
        (2, [given(13)]),
    ]


@pytest.mark.requirement("SCAN-047")
@pytest.mark.parametrize("misread", [18, None, 13])
def test_an_unreadable_page_has_the_number_that_the_page_beside_it_gives(
    misread: int | None,
) -> None:
    left = photo(1, poor(misread, INVENTED), page(13, CROW))
    right = photo(1, page(12, FOX), poor(misread, INVENTED))
    # The number that was misread goes on from the one of the next photo.
    then = photo(2, page(19, OWL))

    if misread != 13:
        assert gives(left) == [(1, [given(12, "unreadable"), given(13)])]
    assert gives(right) == [(1, [given(12), given(13, "unreadable")])]
    assert gives(right, then) == [(1, [given(12), given(13, "unreadable")]), (2, [given(19)])]


@pytest.mark.requirement("SCAN-047")
def test_an_unreadable_page_alone_has_its_number_only_where_a_photo_beside_it_confirms_it() -> None:
    before, after = photo(1, page(12, FOX)), photo(3, page(14, OWL))

    def told(*scans: Scan) -> PageOfPhoto:
        return next(pages[0] for taken, pages in gives(*scans) if taken == 2)

    assert told(before, photo(2, poor(13, INVENTED))) == given(13, "unreadable")
    assert told(photo(2, poor(13, INVENTED)), after) == given(13, "unreadable")
    assert told(before, photo(2, poor(18, INVENTED)), after) == given(None, "unreadable")
    assert told(photo(2, poor(18, INVENTED))) == given(None, "unreadable")
    # Another unreadable page confirms nothing.
    assert told(photo(1, poor(17, INVENTED_TOO)), photo(2, poor(18, INVENTED))) == (
        given(None, "unreadable")
    )


type Told = tuple[int | None, ...]

# A page of the photo, as a function of its number: readable, or of poor legibility.
READABLE, BLURRED = page, poor
NONE: Told = (None, None)
BOTH: Told = (12, 13)


def told_of(scans: Sequence[Scan], taken: int) -> Told:
    """The numbers that are told of the pages of one photo."""
    pages = next(pages for each, pages in gives(*scans) if each == taken)
    return tuple(each.number for each in pages)


@pytest.mark.requirement("SCAN-047")
@pytest.mark.parametrize(
    ("shows", "alone", "after_12", "before_14"),
    [
        (READABLE(13, FOX), 13, 13, 13),
        (READABLE(None, FOX), None, None, None),
        (BLURRED(13, FOX), None, 13, 13),
        (BLURRED(18, FOX), None, None, None),
        (BLURRED(None, FOX), None, None, None),
    ],
    ids=["readable", "readable, no number", "blurred", "blurred, wrong", "blurred, no number"],
)
def test_the_number_told_of_a_photo_of_page_13(
    shows: ReadPage, alone: int | None, after_12: int | None, before_14: int | None
) -> None:
    before, after = photo(1, page(12, CROW)), photo(3, page(14, OWL))

    assert told_of([photo(2, shows)], 2) == (alone,)
    assert told_of([before, photo(2, shows)], 2) == (after_12,)
    assert told_of([photo(2, shows), after], 2) == (before_14,)


@pytest.mark.requirement("SCAN-047")
@pytest.mark.parametrize(
    ("left", "right", "alone", "after_11", "before_14"),
    [
        (READABLE(12, FOX), READABLE(13, CROW), BOTH, BOTH, BOTH),
        (READABLE(12, FOX), READABLE(None, CROW), BOTH, BOTH, BOTH),
        (READABLE(12, FOX), BLURRED(13, CROW), BOTH, BOTH, BOTH),
        (READABLE(12, FOX), BLURRED(18, CROW), BOTH, BOTH, BOTH),
        (READABLE(12, FOX), BLURRED(None, CROW), BOTH, BOTH, BOTH),
        (READABLE(None, FOX), READABLE(13, CROW), BOTH, BOTH, BOTH),
        (READABLE(None, FOX), READABLE(None, CROW), NONE, NONE, NONE),
        (READABLE(None, FOX), BLURRED(13, CROW), NONE, NONE, BOTH),
        (READABLE(None, FOX), BLURRED(18, CROW), NONE, NONE, NONE),
        (READABLE(None, FOX), BLURRED(None, CROW), NONE, NONE, NONE),
        (BLURRED(12, FOX), READABLE(13, CROW), BOTH, BOTH, BOTH),
        (BLURRED(12, FOX), READABLE(None, CROW), NONE, BOTH, NONE),
        (BLURRED(12, FOX), BLURRED(13, CROW), BOTH, BOTH, BOTH),
        (BLURRED(12, FOX), BLURRED(18, CROW), NONE, BOTH, NONE),
        (BLURRED(12, FOX), BLURRED(None, CROW), NONE, BOTH, NONE),
        (BLURRED(27, FOX), READABLE(13, CROW), BOTH, BOTH, BOTH),
        (BLURRED(27, FOX), READABLE(None, CROW), NONE, NONE, NONE),
        (BLURRED(27, FOX), BLURRED(13, CROW), NONE, NONE, BOTH),
        (BLURRED(27, FOX), BLURRED(18, CROW), NONE, NONE, NONE),
        (BLURRED(27, FOX), BLURRED(None, CROW), NONE, NONE, NONE),
        (BLURRED(None, FOX), READABLE(13, CROW), BOTH, BOTH, BOTH),
        (BLURRED(None, FOX), READABLE(None, CROW), NONE, NONE, NONE),
        (BLURRED(None, FOX), BLURRED(13, CROW), NONE, NONE, BOTH),
        (BLURRED(None, FOX), BLURRED(18, CROW), NONE, NONE, NONE),
        (BLURRED(None, FOX), BLURRED(None, CROW), NONE, NONE, NONE),
        # The wrong number follows the photo on the other side of the page beside it.
        (BLURRED(None, FOX), BLURRED(12, CROW), NONE, NONE, NONE),
        (BLURRED(13, FOX), BLURRED(None, CROW), NONE, NONE, NONE),
    ],
)
def test_the_numbers_told_of_a_photo_of_pages_12_and_13(
    left: ReadPage, right: ReadPage, alone: Told, after_11: Told, before_14: Told
) -> None:
    before = photo(1, page(10, prose("hen")), page(11, prose("hare")))
    after = photo(3, page(14, OWL), page(15, prose("goose")))
    spread = photo(2, left, right)

    assert told_of([spread], 2) == alone
    assert told_of([before, spread], 2) == after_11
    assert told_of([spread, after], 2) == before_14


@pytest.mark.requirement("SCAN-047")
@pytest.mark.requirement("SCAN-048")
@pytest.mark.parametrize("retake_of", [1, None], ids=["retake", "no link"])
@pytest.mark.parametrize(
    ("first", "second", "told"),
    [
        ((READABLE(12, FOX), BLURRED(13, CROW)), (BLURRED(None, OWL), BLURRED(13, CROW)), BOTH),
        ((READABLE(12, FOX), BLURRED(13, CROW)), (BLURRED(27, OWL), BLURRED(13, CROW)), BOTH),
        ((READABLE(12, FOX), BLURRED(13, CROW)), (READABLE(None, OWL), BLURRED(13, CROW)), BOTH),
        ((READABLE(12, FOX), BLURRED(13, CROW)), (BLURRED(12, FOX), BLURRED(13, CROW)), BOTH),
        ((BLURRED(12, FOX), READABLE(13, CROW)), (BLURRED(12, FOX), BLURRED(None, OWL)), BOTH),
        ((BLURRED(12, FOX), READABLE(13, CROW)), (BLURRED(12, FOX), BLURRED(18, OWL)), BOTH),
        ((BLURRED(12, FOX), READABLE(13, CROW)), (BLURRED(12, FOX), READABLE(None, OWL)), BOTH),
        # The page on both photos shows a wrong number, which confirms nothing beside it.
        (
            (READABLE(12, FOX), BLURRED(18, CROW)),
            (BLURRED(None, OWL), BLURRED(18, CROW)),
            (None, 13),
        ),
    ],
)
def test_the_numbers_told_of_a_second_photo_of_pages_12_and_13(
    first: tuple[ReadPage, ReadPage],
    second: tuple[ReadPage, ReadPage],
    told: Told,
    retake_of: int | None,
) -> None:
    scans = [photo(1, *first), photo(2, *second, of=retake_of)]
    after = photo(3, page(14, prose("goose")))

    for taken in (scans, [*scans, after]):
        assert told_of(taken, 1) == BOTH
        assert told_of(taken, 2) == told


@pytest.mark.requirement("SCAN-047")
@pytest.mark.requirement("SCAN-048")
@pytest.mark.parametrize("retake_of", [1, None], ids=["retake", "no link"])
@pytest.mark.parametrize(
    ("readable", "blurred", "told"),
    [
        ((page(12, FOX), clipped(None, CROW)), (page(12, FOX), poor(18, CROW)), BOTH),
        (
            (page(12, FOX), page(None, CROW, legibility="partly")),
            (page(12, FOX), poor(18, CROW)),
            BOTH,
        ),
        ((page(12, FOX), page(None, CROW)), (page(12, FOX), poor(18, CROW)), BOTH),
        ((page(12, FOX), page(None, CROW)), (poor(None, FOX), poor(18, CROW)), BOTH),
        ((clipped(None, FOX), page(13, CROW)), (poor(18, FOX), page(13, CROW)), BOTH),
        # No page beside it has a certain number.
        ((page(None, FOX), page(None, CROW)), (poor(None, FOX), poor(18, CROW)), NONE),
        ((page(None, FOX), page(None, CROW)), (poor(12, FOX), poor(18, CROW)), NONE),
        ((page(None, FOX), page(None, CROW)), (poor(None, FOX), poor(13, CROW)), NONE),
        # The two numbers confirm each other.
        ((page(None, FOX), page(None, CROW)), (poor(12, FOX), poor(13, CROW)), BOTH),
    ],
)
def test_a_readable_page_with_only_the_number_of_a_blurred_photo_is_told_by_a_confirmed_one(
    readable: tuple[ReadPage, ReadPage],
    blurred: tuple[ReadPage, ReadPage],
    told: Told,
    retake_of: int | None,
) -> None:
    for first, second in ((readable, blurred), (blurred, readable)):
        scans = [photo(1, *first), photo(2, *second, of=retake_of)]

        assert (told_of(scans, 1), told_of(scans, 2)) == (told, told)


@pytest.mark.requirement("SCAN-047")
def test_a_number_that_only_blurred_photos_show_stays_unsure_over_several_photos() -> None:
    first, blurred = photo(1, page(None, FOX)), photo(2, poor(18, FOX))
    again = photo(3, page(None, FOX))

    assert [told_of([first, blurred, again], taken) for taken in (1, 2, 3)] == [(None,)] * 3
    # A readable photo with the number makes it certain.
    numbered = photo(4, page(18, FOX))
    assert told_of([first, blurred, again, numbered], 1) == (18,)


@pytest.mark.requirement("SCAN-049")
@pytest.mark.parametrize("retake_of", [1, None], ids=["retake", "no link"])
@pytest.mark.parametrize(
    ("first", "second"),
    [
        # The misread number is on the left page of one photo and on the right page of the other.
        ((page(12, FOX), poor(18, CROW)), (poor(18, FOX), page(13, CROW))),
        # The left page of the second photo is the left one by its text, the right by its number.
        ((page(None, FOX), poor(18, CROW)), (poor(18, FOX), page(13, CROW))),
        ((poor(18, FOX), page(None, CROW)), (page(12, FOX), poor(18, CROW))),
    ],
)
def test_two_pages_that_a_misread_number_makes_one_are_told_without_a_number(
    first: tuple[ReadPage, ReadPage], second: tuple[ReadPage, ReadPage], retake_of: int | None
) -> None:
    scans = [photo(1, *first), photo(2, *second, of=retake_of)]

    for told in (told_of(scans, 1), told_of(scans, 2)):
        assert told[0] in (12, None)
        assert told[1] in (13, None)
        assert None in told


def clear_readings(number: int, text: str) -> Sequence[ReadPage]:
    return [page(number, text), page(None, text)]


def clipped_readings(number: int, text: str) -> Sequence[ReadPage]:
    return [clipped(number, text), clipped(None, text)]


def poor_readings(number: int, text: str) -> Sequence[ReadPage]:
    """The readings of a page that can be misread, as 18 or without its number."""
    return [poor(number, text), poor(18, text), poor(None, text)]


@pytest.mark.requirement("SCAN-047")
@pytest.mark.requirement("SCAN-049")
@pytest.mark.parametrize("retake_of", [1, None], ids=["retake", "no link"])
def test_no_two_photos_of_pages_12_and_13_tell_a_wrong_number(retake_of: int | None) -> None:
    """Every pair of photos of the spread, apart from those that differ only in how bad a page is.

    So no page is partly legible, and none is cut off on the second photo.
    """
    # The shortest texts that are compared, which keeps the test fast.
    fox, crow, mist, haze = (prose(name, 30) for name in ("fox", "crow", "mist", "haze"))
    firsts = [
        photo(1, *pages)
        for pages in product(
            [*clear_readings(12, fox), *clipped_readings(12, fox), *poor_readings(12, fox)],
            [*clear_readings(13, crow), *clipped_readings(13, crow), *poor_readings(13, crow)],
        )
    ]
    seconds = [
        photo(2, *pages, of=retake_of)
        for pages in product(
            [*clear_readings(12, fox), *poor_readings(12, fox), *poor_readings(12, mist)],
            [*clear_readings(13, crow), *poor_readings(13, crow), *poor_readings(13, haze)],
        )
    ]

    wrong = [
        (first.pages, second.pages, told)
        for first, second in product(firsts, seconds)
        for each in pages_of_photos([first, second], SESSION.id)
        for told in [tuple(shown.number for shown in each.pages)]
        if told[0] not in (12, None) or told[1] not in (13, None)
    ]

    assert wrong == []


@pytest.mark.requirement("SCAN-050")
@pytest.mark.parametrize(
    ("scans", "taken", "told"),
    [
        (
            [
                photo(1, page(10, OWL), clipped(11, HEN)),
                photo(2, page(12, FOX), clipped(None, CROW)),
                photo(3, page(12, FOX), poor(11, CROW)),
            ],
            2,
            BOTH,
        ),
        (
            [
                photo(1, page(10, OWL), clipped(11, HEN)),
                photo(2, page(12, FOX), clipped(None, CROW)),
                photo(3, page(12, FOX), poor(11, CROW), of=2),
            ],
            2,
            BOTH,
        ),
        (
            [
                photo(1, page(10, OWL), page(11, HEN)),
                photo(2, page(12, FOX), poor(11, INVENTED)),
            ],
            2,
            BOTH,
        ),
        (
            [
                photo(1, page(10, OWL), poor(11, HEN)),
                photo(2, page(12, FOX), poor(11, INVENTED)),
            ],
            1,
            (10, 11),
        ),
        # The retake shows another spread, and 11 is taken as the page 13 that replaces it.
        (
            [
                photo(1, page(10, OWL), clipped(11, HEN)),
                photo(2, page(12, FOX), page(13, CROW), of=1),
            ],
            1,
            (10, None),
        ),
    ],
    ids=[
        "cut off, then misread",
        "misread on the retake",
        "clear before",
        "blurred before",
        "another spread on the retake",
    ],
)
def test_a_photo_tells_no_number_that_the_clear_page_beside_it_contradicts(
    scans: Sequence[Scan], taken: int, told: Told
) -> None:
    assert told_of(scans, taken) == told


SPREADS = (10, 12, 14)


def readings_of(number: int, taken: int) -> st.SearchStrategy[ReadPage]:
    """The readings of a page, of which only a blurred one can show the number of another page."""
    text = prose(f"page{number}x", 30)
    readable = [
        page(number, text),
        page(None, text),
        clipped(number, text),
        clipped(None, text),
        page(number, text, legibility="partly"),
    ]
    blurred = [
        poor(shows, words)
        for words in (text, prose(f"mist{number}x{taken}x", 30))
        for shows in (None, *range(9, 17))
    ]
    return st.sampled_from(readable) | st.sampled_from(blurred)


type Taken = tuple[ReadPage, ReadPage, int | None]


def spreads_of(taken: int) -> st.SearchStrategy[Taken]:
    """The two pages of a photo of one of three spreads, and the earlier photo it takes again."""
    return st.one_of(
        [
            st.tuples(
                readings_of(left, taken),
                readings_of(left + 1, taken),
                st.sampled_from([None, *range(1, taken)]),
            )
            for left in SPREADS
        ]
    )


def photos_of_spreads() -> st.SearchStrategy[Sequence[Taken]]:
    """Two to four photos."""
    one, two, three, four = (spreads_of(taken) for taken in (1, 2, 3, 4))
    return st.one_of(
        st.tuples(one, two), st.tuples(one, two, three), st.tuples(one, two, three, four)
    )


# The same sets of photos in every run.
@settings(derandomize=True, database=None, deadline=None, max_examples=1500)
@given_sets(photos=photos_of_spreads())
@pytest.mark.requirement("SCAN-050")
def test_no_photo_of_a_set_tells_a_number_that_a_clear_page_on_it_contradicts(
    photos: Sequence[Taken],
) -> None:
    scans = [photo(nth, left, right, of=of) for nth, (left, right, of) in enumerate(photos, 1)]

    for (left, right, _), told in zip(photos, pages_of_photos(scans, SESSION.id), strict=True):
        if left.number is not None and left.legibility != "poor":
            assert told.pages[1].number in (left.number + 1, None)
        if right.number is not None and right.legibility != "poor":
            assert told.pages[0].number in (right.number - 1, None)


@pytest.mark.requirement("SCAN-048")
def test_two_numbers_that_do_not_fit_each_other_are_told_of_neither_page_though_each_fits() -> None:
    before, after = photo(1, page(11, OWL)), photo(3, page(19, prose("hen")))

    assert told_of([before, photo(2, poor(12, FOX), poor(18, CROW)), after], 2) == NONE


@pytest.mark.requirement("SCAN-048")
def test_a_page_photographed_between_two_others_keeps_them_from_confirming_a_number() -> None:
    before, between = photo(1, page(11, OWL)), photo(2, page(None, CROW))

    assert told_of([before, between, photo(3, poor(12, FOX))], 3) == (None,)


@pytest.mark.requirement("SCAN-047")
def test_a_number_that_two_pages_show_is_told_of_neither_where_nothing_tells_which_has_it() -> None:
    assert gives(photo(1, page(12, FOX), poor(12, INVENTED))) == [
        (1, [given(None), given(None, "unreadable")])
    ]


@pytest.mark.requirement("SCAN-047")
def test_a_page_without_a_printed_number_has_the_one_that_follows_from_the_page_beside_it() -> None:
    assert gives(photo(1, page(12, FOX), page(None, CROW))) == [(1, [given(12), given(13)])]
    assert gives(photo(1, page(None, FOX), page(13, CROW))) == [(1, [given(12), given(13)])]
    # No page comes before the first.
    assert gives(photo(1, page(None, FOX), page(1, CROW))) == [(1, [given(None), given(1)])]


@pytest.mark.requirement("SCAN-045")
@pytest.mark.parametrize("number", [None, 12])
def test_of_two_pages_of_a_photo_that_become_one_the_one_that_gives_it_is_named(
    number: int | None,
) -> None:
    twice = photo(1, page(None, FOX), clipped(None, FOX))

    assert gives(twice, photo(2, clipped(number, FOX))) == [
        (1, [given(number), not_given(number)]),
        (2, [not_given(number)]),
    ]


@pytest.mark.requirement("SCAN-045")
def test_without_the_removed_better_photo_the_earlier_one_gives_its_page_again() -> None:
    earlier = photo(1, clipped(12, FOX))
    better = photo(2, page(12, FOX))

    assert gives(earlier, better) == [(1, [not_given(12)]), (2, [given(12)])]
    assert gives(earlier, removed(better)) == [(1, [given(12, "cut_off")])]


@pytest.mark.requirement("SCAN-045")
def test_only_a_photo_of_the_reading_session_with_pages_tells_what_it_gives() -> None:
    elsewhere = photo(2, page(12, FOX), session=OTHER_SESSION)

    assert gives(removed(photo(1, page(12, FOX))), elsewhere) == []
    assert gives() == []
