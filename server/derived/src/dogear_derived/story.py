"""What the story notes of a passage are written from.

The values take every scan that one reader made of one book.
"""

from collections.abc import Sequence
from datetime import datetime
from itertools import pairwise

from dogear_derived.missing import missing_pages, places_of_jumps, readable_pages
from dogear_derived.reading import (
    MissingPages,
    Placed,
    ordered,
    passage,
    without_poor_numbers,
)
from dogear_domain.identifiers import ReadingSessionId
from dogear_domain.reading import Page, PageBreak, Scan


def passage_parts(
    scans: Sequence[Scan], session: ReadingSessionId, breaks: Sequence[PageBreak] = ()
) -> Sequence[Sequence[Page]]:
    """The passage, divided where pages are absent.

    Pages are absent where one is missing, is unreadable or has no stored
    text: the text of a blurred page is often made up. A picture or a blank
    page is there and tells nothing. Without page numbers the passage is
    divided wherever its text does not run on, also where a later photo does.
    """
    placed = ordered(readable_pages(scans, session))
    divided = divisions(placed, missing_pages(scans, session, breaks))
    divided |= places_of_jumps(placed, breaks)
    parts: list[list[Page]] = [[]]
    for index, entry in enumerate(placed):
        if index in divided:
            parts.append([])
        if is_unreadable(entry.page):
            parts.append([])
        elif entry.page.words:
            parts[-1].append(entry.page)
    return [part for part in parts if part]


def is_unreadable(page: Page) -> bool:
    return page.legibility == "poor" or page.text is None


def divisions(placed: Sequence[Placed], missing: Sequence[MissingPages]) -> set[int]:
    """The places in the passage before which pages are missing.

    Between two numbered pages with a missing one, a page without a number can
    lie on either side of it, so it is divided from both. No page lies between
    the pages of one photo.
    """
    numbered = [(index, each.page.number) for index, each in enumerate(placed) if each.page.number]
    return {
        place
        for (first, low), (second, high) in pairwise(numbered)
        if any(low <= gap.after and gap.before <= high for gap in missing)
        for place in range(first + 1, second + 1)
        if placed[place - 1].photos.keys().isdisjoint(placed[place].photos)
    }


def numbers_of(scans: Sequence[Scan], session: ReadingSessionId) -> Sequence[int]:
    """The page numbers of the passage, in order, without those of unreadable pages."""
    pages = passage([without_poor_numbers(scan) for scan in scans], session)
    return sorted(page.number for page in pages if page.number is not None)


def earlier_sessions(
    scans: Sequence[Scan], finishes: Sequence[datetime], session: ReadingSessionId
) -> Sequence[ReadingSessionId]:
    """The handed-in reading sessions that come before this one, the earliest first.

    Since the book was last finished. By their middle page number where each
    has numbers, so that one misread number does no harm, else by the stop. One
    with only pictures tells nothing, so it is none of them.
    """
    stops = {scan.session: scan.stopped_at for scan in scans}

    def round_of(other: ReadingSessionId) -> datetime | None:
        return max((moment for moment in finishes if moment <= stops[other]), default=None)

    handed_in = {
        scan.session
        for scan in scans
        if scan.handed_in_at and any(page.words for page in scan.pages)
    }
    others = [
        other for other in handed_in if other != session and round_of(other) == round_of(session)
    ]
    numbers = {each: numbers_of(scans, each) for each in (session, *others)}
    by_number = all(numbers.values())

    def place(each: ReadingSessionId) -> tuple[int, datetime, ReadingSessionId]:
        middle = numbers[each][len(numbers[each]) // 2] if by_number else 0
        return (middle, stops[each], each)

    return sorted((other for other in others if place(other) < place(session)), key=place)


def absent_before(
    scans: Sequence[Scan],
    session: ReadingSessionId,
    earlier: Sequence[ReadingSessionId],
    noted: Sequence[ReadingSessionId],
) -> bool:
    """Whether pages lie before the passage of which the earlier notes say nothing.

    An earlier reading session without notes is such a gap, and so is an
    unreadable page at the start of the passage or at the end of the one
    before. With page numbers, the passage follows on when an earlier one has
    its first page or the page before it, whatever stray numbers it has.
    """
    if set(earlier) - set(noted):
        return True
    cleaned = [without_poor_numbers(scan) for scan in scans]
    first = passage(cleaned, session)[:1]
    ends = [*first]
    if earlier:
        ends.extend(passage(cleaned, earlier[-1])[-1:])
    if any(is_unreadable(page) for page in ends):
        return True
    before = {number for other in earlier for number in numbers_of(scans, other)}
    own = numbers_of(scans, session)
    return bool(before and own) and not before & {own[0] - 1, own[0]}
