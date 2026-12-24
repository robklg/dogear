"""Which pages of a passage no photo shows, by the page numbers and by the text.

The numbers name the missing pages, and the text withdraws one where it runs
on. Without any number the text names them. The values take every scan that
one reader made of one book, and the page breaks of the reading session.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from functools import cache
from itertools import pairwise

from dogear_derived.reading import (
    MOST_MISSING,
    MissingPages,
    Placed,
    gaps,
    pages_by_number,
    placed_pages,
    without_poor_numbers,
)
from dogear_domain.identifiers import ReadingSessionId, ScanId
from dogear_domain.reading import BreakAnswer, Page, PageBreak, PageDigest, Scan, word_runs

# With more jumps in the text than this, the photos are not in the order of the book.
MOST_JUMPS = 3

type Answers = Mapping[tuple[PageDigest, PageDigest], BreakAnswer]
type Pair = tuple[Placed, Placed]


@dataclass(frozen=True, slots=True)
class MissingBetween:
    """A page that is missing between two photos of a book without page numbers."""

    after: ScanId
    before: ScanId


def missing_pages(
    scans: Sequence[Scan], session: ReadingSessionId, breaks: Sequence[PageBreak] = ()
) -> Sequence[MissingPages]:
    """Return where the numbers say that pages are missing and the text does not run on."""
    placed = readable_pages(scans, session)
    answers = answers_of(breaks)
    return [gap for gap in gaps(placed) if not is_withdrawn(placed, gap, answers)]


def missing_between_photos(
    scans: Sequence[Scan], session: ReadingSessionId, breaks: Sequence[PageBreak]
) -> Sequence[MissingBetween]:
    """Return between which photos of a book without numbers a page is missing, in their order.

    A reader photographs a forgotten page after the others. So a jump in the
    text is no missing page where another photographed page may belong there,
    and none is one where all pages may run on in another order.
    """
    if has_numbers(scans, session):
        return []
    placed = readable_pages(scans, session)
    answers = answers_of(breaks)
    jumps = text_jumps(placed, answers)
    parts = stretches(placed, answers)
    if len(jumps) > MOST_JUMPS or may_all_join(parts, answers):
        return []
    return [
        MissingBetween(first_photo(end, scans), first_photo(start, scans))
        for end, start in jumps
        if not may_be_filled((end, start), parts, answers)
    ]


def breaks_to_check(
    scans: Sequence[Scan], session: ReadingSessionId, breaks: Sequence[PageBreak]
) -> Sequence[tuple[Page, Page]]:
    """Return the page breaks without an answer that can change which pages are missing.

    The answers to these can bring others: ask again until there are none.
    """
    placed = readable_pages(scans, session)
    answers = answers_of(breaks)
    if has_numbers(scans, session):
        wanted = [
            pair
            for gap in gaps(placed)
            if not is_withdrawn(placed, gap, answers)
            for way in ways_over(placed, gap)
            if all(runs_on(pair, answers) or is_open(pair, answers) for pair in way)
            for pair in way
            if not runs_on(pair, answers)
        ]
    else:
        wanted = [pair for pair in photo_breaks(placed) if is_open(pair, answers)]
        jumps = text_jumps(placed, answers)
        if not wanted and 0 < len(jumps) <= MOST_JUMPS:
            parts = stretches(placed, answers)
            wanted = [pair for pair in other_order(parts) if is_open(pair, answers)]
    pages = {
        (first.page.digest, second.page.digest): (first.page, second.page)
        for first, second in wanted
    }
    return list(pages.values())


def places_of_jumps(placed: Sequence[Placed], breaks: Sequence[PageBreak]) -> set[int]:
    """The places in a passage without numbers before which the text does not run on."""
    if any(entry.page.number is not None for entry in placed):
        return set()
    starts = {id(start) for _, start in text_jumps(placed, answers_of(breaks))}
    return {place for place, entry in enumerate(placed) if id(entry) in starts}


def readable_pages(scans: Sequence[Scan], session: ReadingSessionId) -> Sequence[Placed]:
    """The pages of a session in the order of the photos, without the numbers of unreadable ones."""
    return placed_pages([without_poor_numbers(scan) for scan in scans], session, cache(word_runs))


def has_numbers(scans: Sequence[Scan], session: ReadingSessionId) -> bool:
    return any(
        page.number is not None for scan in scans if scan.session == session for page in scan.pages
    )


def answers_of(breaks: Sequence[PageBreak]) -> Answers:
    return {(each.first, each.second): each.answer for each in breaks}


def runs_on(pair: Pair, answers: Answers) -> bool:
    """Whether the text runs on over a page break. Between two facing pages it does."""
    first, second = pair
    return answers.get((first.page.digest, second.page.digest)) == "runs_on" or any(
        second.photos.get(photo) == position + 1 for photo, position in first.photos.items()
    )


def is_open(pair: Pair, answers: Answers) -> bool:
    """Whether a page break has no answer yet and can get one.

    A page that is cut off or not clear ends or starts at the wrong word.
    """
    first, second = pair
    return (
        (first.page.digest, second.page.digest) not in answers
        and first.page.digest != second.page.digest
        and first.photos.keys().isdisjoint(second.photos)
        and all(
            entry.page.words
            and entry.page.text is not None
            and entry.page.framing == "whole"
            and entry.page.legibility == "clear"
            for entry in pair
        )
    )


def is_withdrawn(placed: Sequence[Placed], gap: MissingPages, answers: Answers) -> bool:
    return any(all(runs_on(pair, answers) for pair in way) for way in ways_over(placed, gap))


def ways_over(placed: Sequence[Placed], gap: MissingPages) -> Sequence[Sequence[Pair]]:
    """The page breaks that lead over a gap between two numbers, each way as its breaks.

    One way goes directly. Another goes in the order of the photos, over the
    pages photographed between: the number of one of them may be misread. A
    page without text tells nothing, so a way passes over it.
    """
    numbered = sorted(pages_by_number(placed)[0], key=lambda each: (each[0], each[1].place))
    with_text = [(number, entry) for number, entry in numbered if entry.page.words]
    before = [entry for number, entry in with_text if number <= gap.after]
    after = [entry for number, entry in with_text if number >= gap.before]
    if not before or not after:
        return []
    direct = (before[-1], after[0])
    start, end = sorted(direct, key=lambda entry: entry.place)
    between = [
        entry for entry in placed if entry.page.words and start.place < entry.place < end.place
    ]
    by_photo = list(pairwise([start, *between, end]))
    is_other = by_photo != [direct] and len(between) <= MOST_MISSING
    return [[direct], by_photo] if is_other else [[direct]]


def photo_breaks(placed: Sequence[Placed]) -> Sequence[Pair]:
    """The page breaks between photos that follow each other.

    A page without text on one of the two photos is passed over. One on a photo
    between them can lie on either side of a missing page.
    """
    with_text = [index for index, entry in enumerate(placed) if entry.page.words]
    return [
        (placed[first], placed[second])
        for first, second in pairwise(with_text)
        if placed[first].photos.keys().isdisjoint(placed[second].photos)
        and all(
            entry.photos.keys() & (placed[first].photos.keys() | placed[second].photos.keys())
            for entry in placed[first + 1 : second]
        )
    ]


def text_jumps(placed: Sequence[Placed], answers: Answers) -> Sequence[Pair]:
    """The breaks between photos over which the text does not run on."""
    return [
        (first, second)
        for first, second in photo_breaks(placed)
        if answers.get((first.page.digest, second.page.digest)) == "does_not"
    ]


def stretches(placed: Sequence[Placed], answers: Answers) -> Sequence[Pair]:
    """The first and the last page of each stretch that certainly runs on, in the photo order."""
    with_text = [entry for entry in placed if entry.page.words]
    cuts = [pair for pair in pairwise(with_text) if not runs_on(pair, answers)]
    starts = [*with_text[:1], *(start for _, start in cuts)]
    ends = [*(end for end, _ in cuts), *with_text[-1:]]
    return list(zip(starts, ends, strict=True))


def other_order(parts: Sequence[Pair]) -> Sequence[Pair]:
    """The page breaks that would join the stretches in another order."""
    return [
        (end, start)
        for of_end, (_, end) in enumerate(parts)
        for of_start, (start, _) in enumerate(parts)
        if of_start not in (of_end, of_end + 1)
    ]


def goes_on(pair: Pair, answers: Answers) -> bool:
    """Whether the text runs on, or the check that tells it is still to come."""
    return runs_on(pair, answers) or is_open(pair, answers)


def answer_on(pair: Pair, answers: Answers) -> BreakAnswer | None:
    first, second = pair
    return answers.get((first.page.digest, second.page.digest))


def may_all_join(parts: Sequence[Pair], answers: Answers) -> bool:
    """Whether the stretches are one text in some order, as when later pages came first.

    An unclear answer does not count: a first page that starts a chapter is
    unclear after most pages.
    """
    joined = [
        any(
            goes_on((end, start), answers)
            for of_start, (start, _) in enumerate(parts)
            if of_start != of_end
        )
        for of_end, (_, end) in enumerate(parts)
    ]
    return sum(joined) >= len(parts) - 1


def may_be_filled(jump: Pair, parts: Sequence[Pair], answers: Answers) -> bool:
    """Whether a photographed page may belong in a jump of the text.

    A forgotten page is photographed after the others. So a stretch that was
    photographed later may belong there unless both its page breaks say that
    it does not. And the page after the jump may itself be the forgotten one,
    where it is unclear whether an earlier stretch goes on in it.
    """
    end, start = jump
    place = next(nth for nth, (_, last) in enumerate(parts) if last is end)
    for nth, (other_start, other_end) in enumerate(parts):
        if nth in (place, place + 1):
            continue
        into, out = (end, other_start), (other_end, start)
        if goes_on(into, answers) or goes_on(out, answers):
            return True
        if nth < place and answer_on(out, answers) == "unclear":
            return True
        if nth > place and any(answer_on(link, answers) != "does_not" for link in (into, out)):
            return True
    return False


def first_photo(entry: Placed, scans: Sequence[Scan]) -> ScanId:
    """The photo where the page was first photographed, which a retake does not move."""
    showing = [scan for scan in scans if scan.id in entry.photos]
    return min(showing, key=lambda scan: (scan.taken_at, scan.id)).id
