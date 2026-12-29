"""Derived values of reading sessions.

The values of pages take every scan that one reader made of one book.
"""

from collections import Counter
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta
from functools import cache
from itertools import pairwise
from typing import Literal

from dogear_domain.identifiers import BookId, ReadingSessionId, ScanId
from dogear_domain.reading import (
    AwaitingSummary,
    FinishedBook,
    HandedInReadingSession,
    Page,
    ReadingInterval,
    ReadingSession,
    Scan,
    intervals_of,
    word_runs,
)

type StoppedReadingSession = AwaitingSummary | HandedInReadingSession
# Gives the runs of words of a text.
type Runs = Callable[[str], frozenset[str]]
type RetakeReason = Literal["cut_off", "unreadable"]

# Two pages that share this much of the shorter one's runs of words are one page.
SAME_SHARE = 0.8
# Two pages that share less than this are two, also where both show the same number.
OTHER_SHARE = 0.2
# Under this many words a page has too few runs to compare.
SHORT_PAGE = 30
# Between two numbers that lie further apart than this leaves room for, one of them is wrong.
MOST_MISSING = 2


def timer_time(session: ReadingSession) -> timedelta:
    """Return how long the timer ran: the sum of the reading intervals that ended."""
    return sum((length_of(session, interval) for interval in intervals_of(session)), timedelta(0))


def length_of(session: ReadingSession, interval: ReadingInterval) -> timedelta:
    """A stop before the start is a fault (SES-002), and so is a moment without a time zone.

    Such a moment would be read in the time zone of the machine.
    """
    moments = (interval.started_at, interval.stopped_at)
    if any(moment.utcoffset() is None for moment in moments):
        raise ValueError(f"reading session {session.id} has a moment without a time zone")
    # Two moments of one time zone subtract as the clock on the wall shows
    # them, which is an hour off across a change of daylight saving time.
    read = interval.stopped_at.astimezone(UTC) - interval.started_at.astimezone(UTC)
    if read < timedelta(0):
        raise ValueError(f"reading session {session.id} stopped before it started")
    return read


def time_of_intervals(
    session: ReadingSession, reading_time: timedelta
) -> Sequence[tuple[ReadingInterval, timedelta]]:
    """The part of a reading time on each reading interval.

    A reading time that is shorter than the timer is taken from the longest intervals first, as
    a timer that ran on is the longest one.
    """
    by_length = sorted(intervals_of(session), key=lambda each: length_of(session, each))
    parts: list[tuple[ReadingInterval, timedelta]] = []
    left = reading_time
    for place, interval in enumerate(by_length):
        part = min(length_of(session, interval), left // (len(by_length) - place))
        left -= part
        parts.append((interval, part))
    return parts


def time_of_days(
    session: ReadingSession, reading_time: timedelta
) -> Mapping[date | None, timedelta]:
    """The part of a reading time on each day of the reading intervals (SES-019).

    The day is None where the first interval has none.
    """
    days: dict[date | None, timedelta] = {}
    for interval, part in time_of_intervals(session, reading_time):
        days[interval.day] = days.get(interval.day, timedelta(0)) + part
    return days


def started_last[Session: ReadingSession](sessions: Collection[Session]) -> Session | None:
    """Return the reading session of one reader that started last, handed in or not.

    Of equals, that is the one with the highest identifier.
    """
    return max(sessions, key=lambda each: (each.started_at, each.id), default=None)


def bookmarks(
    sessions: Sequence[HandedInReadingSession], finished: Sequence[FinishedBook]
) -> Mapping[BookId, HandedInReadingSession]:
    """Return for each book of one reader the reading session where the reader left off.

    That is the one that stopped last. A book that was finished after it has
    none: the reader starts it afresh.
    """
    last = {
        session.book: session
        for session in sorted(sessions, key=lambda each: (each.stopped_at, each.id))
    }
    return {
        book: session for book, session in last.items() if not finished_after(session, finished)
    }


def finished_after(session: HandedInReadingSession, finished: Sequence[FinishedBook]) -> bool:
    """Whether the book of a reading session of one reader was finished after it stopped."""
    return any(
        each.book == session.book and each.finished_at > session.stopped_at for each in finished
    )


def since_last_finish(
    sessions: Sequence[HandedInReadingSession], finished: Sequence[FinishedBook], book: BookId
) -> Sequence[HandedInReadingSession]:
    """Return the reading sessions of one reader in the book since they last finished it."""
    return [
        session
        for session in sessions
        if session.book == book and not finished_after(session, finished)
    ]


def book_starts(
    sessions: Sequence[HandedInReadingSession], finished: Sequence[FinishedBook]
) -> frozenset[ReadingSessionId]:
    """Return the reading sessions of one reader that start a book.

    In the order of the stops, that is the first of each book, and the first
    since each finish of it.
    """
    starts: set[ReadingSessionId] = set()
    stops: dict[BookId, datetime] = {}
    for session in sorted(sessions, key=lambda each: (each.stopped_at, each.id)):
        before = stops.get(session.book)
        if before is None or any(
            each.book == session.book and before < each.finished_at <= session.stopped_at
            for each in finished
        ):
            starts.add(session.id)
        stops[session.book] = session.stopped_at
    return frozenset(starts)


@dataclass(frozen=True, slots=True)
class FinishedBookSessions:
    """A finished book of one reader, with the reading sessions of the last time they read it."""

    book: BookId
    finished_at: datetime
    sessions: Sequence[HandedInReadingSession]


def finished_book_sessions(
    sessions: Sequence[HandedInReadingSession], finished: Sequence[FinishedBook]
) -> Sequence[FinishedBookSessions]:
    """Return the finished books of one reader, the one finished last first.

    The reading sessions of a book are those of its last time: a finish with no
    reading session since the one before it does not start a new one.
    """
    finishes: dict[BookId, list[datetime]] = {}
    for each in finished:
        finishes.setdefault(each.book, []).append(each.finished_at)
    found: list[FinishedBookSessions] = []
    for book, moments in finishes.items():
        own = [session for session in sessions if session.book == book]
        if not all(finished_after(session, finished) for session in own):
            continue
        last_stop = max((session.stopped_at for session in own), default=None)
        since = (
            None
            if last_stop is None
            else max((moment for moment in moments if moment <= last_stop), default=None)
        )
        counted = [session for session in own if since is None or session.stopped_at >= since]
        in_order = sorted(counted, key=lambda session: (session.stopped_at, session.id))
        found.append(FinishedBookSessions(book, max(moments), in_order))
    by_book = sorted(found, key=lambda each: each.book)
    return sorted(by_book, key=lambda each: each.finished_at, reverse=True)


@dataclass(frozen=True, slots=True)
class Placed:
    """A page of a passage, at the place among the photos where it was first photographed."""

    place: int
    # The photos that show the page, each with the place of the page on it.
    photos: Mapping[ScanId, int]
    page: Page
    # The photo that gives the page.
    given_by: ScanId
    # The place of the page on the photo that gives it. `photos` holds only one for each
    # photo, also where two of its pages became this one.
    position: int
    # Every page of a photo that is this page, by the photo and its place on it.
    shown_at: frozenset[tuple[ScanId, int]]
    # The number that the photos show on this page and on another, where nothing tells which has it.
    number_in_doubt: int | None = None
    # Whether only pages of poor legibility show the number, also where a readable one gives the
    # page. Only the number that is told of a page depends on it.
    has_poor_number: bool = False


def badness(page: Page) -> int:
    """How little a photo gives of a page, from 0. A page of an earlier version was not judged.

    An unreadable page is the worst, then one without text, then one that is
    clipped, then one that is partly legible, then one that is partial.
    """
    if page.legibility == "poor":
        return 8
    if not page.words:
        return 7
    framing = {"clipped": 4, "partial": 1}.get(page.framing or "whole", 0)
    return framing + (2 if page.legibility == "partly" else 0)


def rank(page: Page) -> tuple[int, int]:
    """Order the photos of one page, the best first, whatever the order in which they were taken.

    Of two that lack text alike, the one with more words is better. The words of
    an unreadable page say nothing: a model makes some up.
    """
    lacks_text = page.framing in ("clipped", "partial") and page.legibility != "poor"
    return (badness(page), -page.words if lacks_text else 0)


def flaws(placed: Sequence[Placed]) -> Sequence[tuple[Placed, RetakeReason]]:
    """The pages to take again, in the order of the book, with the reason.

    A page read in part starts or ends a passage, so a partial page there is
    as it should be, also beside a page without text.
    """
    found: list[tuple[Placed, RetakeReason]] = []
    with_text = [entry for entry in ordered(placed) if entry.page.words]
    for index, entry in enumerate(with_text):
        in_the_middle = 0 < index < len(with_text) - 1
        if entry.page.legibility in ("poor", "partly"):
            found.append((entry, "unreadable"))
        elif entry.page.framing == "clipped" or (in_the_middle and entry.page.framing == "partial"):
            found.append((entry, "cut_off"))
    return found


def runs_of(page: Page, runs: Runs) -> frozenset[str]:
    """The runs of words of a page, none where its text is absent."""
    return runs(page.text) if page.text is not None else frozenset()


def shares_text(one: Page, other: Page, runs: Runs) -> bool:
    """Whether two pages hold the text of one page.

    A short page has too few runs of words to compare, so only an equal text
    counts for it. Two pages without text can hold two pictures.
    """
    if one.digest == other.digest:
        return one.words > 0
    if min(one.words, other.words) < SHORT_PAGE:
        return False
    share = shared_part(one, other, runs)
    return share is not None and share >= SAME_SHARE


def shared_part(one: Page, other: Page, runs: Runs) -> float | None:
    """The part of the shorter page's runs that the other has, None where it has none."""
    ours, theirs = runs_of(one, runs), runs_of(other, runs)
    # By words: a page that repeats itself has few runs of its own, also when it is long.
    shorter = ours if one.words <= other.words else theirs
    return len(ours & theirs) / len(shorter) if shorter else None


def holds_other_text(one: Page, other: Page, runs: Runs) -> bool:
    """Whether two pages are certainly not one, whatever numbers were read on them.

    Two photos of one page can show other lines of it, and a model makes up
    words that it cannot read, so only whole and clear pages tell. Two short
    ones can be two readings of one page.
    """
    if any(page.framing != "whole" or page.legibility != "clear" for page in (one, other)):
        return False
    if one.text is None or other.text is None or max(one.words, other.words) < SHORT_PAGE:
        return False
    share = shared_part(one, other, runs)
    return share is None or share < OTHER_SHARE


def same_page(one: Page, other: Page, runs: Runs) -> bool:
    if one.number is not None and other.number is not None:
        return one.number == other.number and not holds_other_text(one, other, runs)
    return shares_text(one, other, runs)


def placed_pages(scans: Sequence[Scan], session: ReadingSessionId, runs: Runs) -> list[Placed]:
    """The pages of a session, each once, in the order of the photos.

    Of the photos of one page, the one that was taken last gives the page,
    unless an earlier one is better. A number that it lacks stays.
    """
    return _each_page_once({scan.id: scan for scan in scans if scan.session == session}, runs)


def pages_read(scans: Sequence[Scan], sessions: Collection[ReadingSessionId]) -> int:
    """How many pages reading sessions of one book read, each page once."""
    own = {scan.id: scan for scan in scans if scan.session in sessions}
    return len(_each_page_once(own, cache(word_runs)))


def _each_page_once(own: Mapping[ScanId, Scan], runs: Runs) -> list[Placed]:
    placed: list[Placed] = []
    place = 0
    for scan in sorted(own.values(), key=lambda scan: (scan.taken_at, scan.id)):
        before = placed
        unmatched: list[Placed] = []
        shown = [
            Placed(
                place=place + position,
                photos={scan.id: position},
                page=page,
                given_by=scan.id,
                position=position,
                shown_at=frozenset({(scan.id, position)}),
                has_poor_number=page.number is not None and page.legibility == "poor",
            )
            for position, page in enumerate(scan.pages, 1)
        ]
        place += len(shown)
        original = taken_again(scan, own)
        for new in text_first(shown):
            earlier = matching(placed, new, runs) or beside_same_page(placed, new)
            if earlier:
                is_retake = original is not None and any(
                    original.id in entry.photos for entry in earlier
                )
                placed = joined(placed, earlier, new, is_retake=is_retake)
            else:
                unmatched.append(new)
        # After all the matches, so that a page that is there already replaces no other.
        for new, earlier in retaken(placed, unmatched, original, before):
            placed = joined(placed, earlier, new, is_retake=True, is_only_linked=True)
    placed = without_repeated_numbers(sorted(placed, key=lambda entry: entry.place), runs)
    return sorted(placed, key=lambda entry: entry.place)


def text_first(pages: Sequence[Placed]) -> Sequence[Placed]:
    """The pages, those without text last, and of these the ones without a number.

    Only the page beside such a one tells which page it is.
    """
    return sorted(
        pages,
        key=lambda entry: (entry.page.words == 0, not entry.page.words and not entry.page.number),
    )


def beside_same_page(placed: Sequence[Placed], new: Placed) -> Sequence[Placed]:
    """The placed page without text that lies on the same side of the same page as a new one."""
    if new.page.words:
        return []
    side = new.photos[new.given_by]
    facing = [entry for entry in placed if new.given_by in entry.photos]
    return [
        entry
        for entry in placed
        if not entry.page.words
        and new.given_by not in entry.photos
        and any(
            entry.photos[photo] - position == side - other.photos[new.given_by]
            for other in facing
            for photo, position in other.photos.items()
            if photo in entry.photos
        )
    ][-1:]


def without_repeated_numbers(placed: Sequence[Placed], runs: Runs) -> list[Placed]:
    """The placed pages, where a number of two pages stays with the one that it fits."""
    showing: dict[int, list[Placed]] = {}
    for entry in placed:
        if entry.page.number is not None:
            showing.setdefault(entry.page.number, []).append(entry)
    kept = [entry for entry in placed if entry.page.number is None]
    cleared: list[Placed] = []
    for number, entries in showing.items():
        fitting = [entry for entry in entries if fits_facing_page(placed, entry)] or [
            entry for entry in entries if fits_photo_order(placed, entry)
        ]
        right = entries if len(entries) == 1 else fitting if len(fitting) == 1 else []
        kept.extend(right)
        doubt = None if right else number
        cleared.extend(
            replace(entry, page=replace(entry.page, number=None), number_in_doubt=doubt)
            for entry in entries
            if entry not in right
        )
    for entry in cleared:
        kept = with_cleared(kept, entry, runs)
    return kept


def with_cleared(placed: Sequence[Placed], cleared: Placed, runs: Runs) -> list[Placed]:
    """The placed pages with one that lost its number, joined with another photo of it, if any.

    Its number told it apart from that photo until now.
    """
    for other in placed:
        is_apart = cleared.photos.keys().isdisjoint(other.photos)
        if is_apart and shares_text(cleared.page, other.page, runs):
            rest = [entry for entry in placed if entry is not other]
            return joined(rest, [cleared], other)
    return [*placed, cleared]


def fits_facing_page(placed: Sequence[Placed], entry: Placed) -> bool:
    """Whether the number of a page goes with that of the page beside it on a photo."""
    return any(
        other is not entry
        and other.page.number is not None
        and entry.page.number == other.page.number + position - other.photos[photo]
        for other in placed
        for photo, position in entry.photos.items()
        if photo in other.photos
    )


def fits_photo_order(placed: Sequence[Placed], entry: Placed) -> bool:
    """Whether the number of a page follows the one photographed before it, or precedes the next."""
    if entry.page.number is None:
        return False
    numbered = [(each.place, each.page.number) for each in placed if each.page.number is not None]
    before = [number for place, number in numbered if place < entry.place]
    after = [number for place, number in numbered if place > entry.place]
    return before[-1:] == [entry.page.number - 1] or after[:1] == [entry.page.number + 1]


def taken_again(retake: Scan, scans: Mapping[ScanId, Scan]) -> Scan | None:
    """The photo that a retake takes again, or None.

    A removed photo shows nothing to replace. When it was a retake itself, the
    photo that it took again is there to repair.
    """
    seen: set[ScanId] = set()
    photo = retake.retake_of
    while photo is not None and photo in scans and photo not in seen:
        if scans[photo].pages:
            return scans[photo]
        seen.add(photo)
        photo = scans[photo].retake_of
    return None


def matching(placed: Sequence[Placed], new: Placed, runs: Runs) -> Sequence[Placed]:
    """The placed pages of other photos that are the same page by number or text."""
    earlier = [
        entry
        for entry in placed
        if new.given_by not in entry.photos and same_page(entry.page, new.page, runs)
    ]
    # A page without a number can match pages of several numbers. It replaces one.
    numbers = [entry.page.number for entry in earlier if entry.page.number is not None]
    number = new.page.number or (numbers[-1] if numbers else None)
    same = [entry for entry in earlier if number is not None and entry.page.number == number]
    # Two pages can show one number, where one of them was read wrongly. It replaces one of these.
    alike = [entry for entry in same if shares_text(entry.page, new.page, runs)]
    replaced = (alike or same)[-1:]
    return [entry for entry in earlier if entry.page.number is None or entry in replaced]


def may_be_same(old: Page, new: Page) -> bool:
    """Whether a short page may be the one that a retake shows, though nothing matches.

    A long one is not: a few words beside the retake would take its place.
    """
    has_numbers = old.number is not None and new.number is not None
    return not has_numbers and old.words < SHORT_PAGE


def retaken(
    placed: Sequence[Placed],
    retake: Sequence[Placed],
    original: Scan | None,
    before: Sequence[Placed],
) -> Sequence[tuple[Placed, Sequence[Placed]]]:
    """Each page of a retake that matches no page, with the page whose place it takes, if any.

    A bad photo mostly shows no number or a wrong one, and text that shares
    nothing with the page. So the place on the photo tells the pages, where the
    two photos show as many. A short page with the number of the new one is it.
    A page that was not to be taken again, in the pages `before` the retake, is
    only replaced where it may be the same one.
    """
    if original is None:
        return [(new, []) for new in retake]
    photo = original.id
    flawed = {entry.place for entry, _ in flaws(before)}
    left = {
        entry.photos[photo]: entry
        for entry in placed
        if photo in entry.photos and all(new.given_by not in entry.photos for new in retake)
    }
    taken: dict[int, Placed] = {}
    for new in retake:
        for position, entry in list(left.items()):
            is_short = entry.page.words < SHORT_PAGE
            if new.page.number and entry.page.number == new.page.number and is_short:
                taken[new.place] = left.pop(position)
    aligned = retake if shows_as_many(placed, retake, original) else ()
    for new in aligned:
        position = new.photos[new.given_by]
        entry = left.get(position) if new.place not in taken else None
        if entry and (entry.place in flawed or may_be_same(entry.page, new.page)):
            taken[new.place] = left.pop(position)
    for new in text_first(retake):
        rest = [entry for entry in left.values() if entry.place in flawed]
        if new.place not in taken and rest:
            taken[new.place] = min(rest, key=lambda entry: unlikeness(entry, new, photo))
            del left[taken[new.place].photos[photo]]
    return [(new, [taken[new.place]] if new.place in taken else []) for new in retake]


def shows_as_many(placed: Sequence[Placed], retake: Sequence[Placed], original: Scan) -> bool:
    """Whether a retake shows as many pages as its photo, those that matched included."""
    photos = {new.given_by for new in retake}
    matched = sum(not photos.isdisjoint(entry.photos) for entry in placed)
    return matched + len(retake) == len(original.pages)


def unlikeness(entry: Placed, new: Placed, photo: ScanId) -> tuple[int, bool, bool, int]:
    """Order the pages of a photo by how little they look like the page that a retake shows."""
    has_numbers = new.page.number is not None and entry.page.number is not None
    position = entry.photos[photo]
    return (-badness(entry.page), has_numbers, position != new.photos[new.given_by], position)


def joined(
    placed: Sequence[Placed],
    earlier: Sequence[Placed],
    new: Placed,
    *,
    is_retake: bool = False,
    is_only_linked: bool = False,
) -> list[Placed]:
    """The placed pages with one page in place of the earlier ones and the new one.

    Where only the link of a retake joins them, the number that an unreadable
    page shows is not passed on: it is often wrong, and nothing confirms it.
    """
    # Of equals, `min` gives the first, so the new page stands before the last of the earlier ones.
    standing = min(
        (new, *reversed(earlier)),
        # Only a retake tells that an unreadable page has no text: a number can be misread.
        key=lambda entry: (not is_retake and not entry.page.words, rank(entry.page)),
    )
    numbers = [
        entry.page.number
        for entry in (*earlier, new)
        if entry.page.number is not None
        and not (is_only_linked and entry.page.legibility == "poor")
    ]
    number = standing.page.number or (numbers[-1] if numbers else None)
    photos = dict(new.photos)
    for entry in earlier:
        photos.update(entry.photos)
    first = min(entry.place for entry in (*earlier, new))
    page = replace(standing.page, number=number)
    showing = [entry for entry in (*earlier, new) if entry.page.number == number]
    return [
        *(entry for entry in placed if entry not in earlier),
        Placed(
            place=first,
            photos=photos,
            page=page,
            given_by=standing.given_by,
            position=standing.position,
            shown_at=new.shown_at.union(*(entry.shown_at for entry in earlier)),
            has_poor_number=number is not None and all(entry.has_poor_number for entry in showing),
        ),
    ]


def passage(scans: Sequence[Scan], session: ReadingSessionId) -> Sequence[Page]:
    """Return the pages of a session, each once, in the order of the book.

    A page with a number sorts by it. A page without one stays beside the
    numbered page on its photo, else beside the one photographed before it,
    else beside the one after it. Without any number the order of the photos
    holds.
    """
    return [entry.page for entry in ordered(placed_pages(scans, session, cache(word_runs)))]


def ordered(placed: Sequence[Placed]) -> Sequence[Placed]:
    """The placed pages in the order of the book."""
    numbered = [(index, entry) for index, entry in enumerate(placed) if entry.page.number]

    def key(indexed: tuple[int, Placed]) -> tuple[int, int, int, int]:
        """The number, place and side of the numbered page that the page goes with."""
        index, entry = indexed
        if entry.page.number is not None:
            return (entry.page.number, index, 0, index)
        for anchor_index, anchor in numbered:
            for photo, position in entry.photos.items():
                if photo in anchor.photos:
                    side = 1 if position > anchor.photos[photo] else -1
                    return (anchor.page.number or 0, anchor_index, side, index)
        before = [anchor for anchor in numbered if anchor[0] < index]
        if not numbered:
            return (0, 0, 0, index)
        anchor_index, anchor = before[-1] if before else numbered[0]
        return (anchor.page.number or 0, anchor_index, 1 if before else -1, index)

    return [entry for _, entry in sorted(enumerate(placed), key=key)]


@dataclass(frozen=True, slots=True)
class ReadCount:
    """What counts for a reading session: the words and the pages of its passage."""

    words: int
    pages: int


def read_count(scans: Sequence[Scan], session: ReadingSessionId) -> ReadCount:
    """Return what counts for a session."""
    pages = passage(scans, session)
    return ReadCount(words=sum(page.words for page in pages), pages=len(pages))


def last_page(scans: Sequence[Scan], session: ReadingSessionId) -> int | None:
    """Return the highest page number of the passage of a session.

    A number that two pages show counts: one of them has it.
    """
    placed = placed_pages(scans, session, cache(word_runs))
    numbers = (entry.page.number or entry.number_in_doubt for entry in placed)
    return max((number for number in numbers if number is not None), default=None)


@dataclass(frozen=True, slots=True)
class PhotoToRetake:
    """A photo that gives a passage a page that is better taken again."""

    scan: ScanId
    reason: RetakeReason


def photos_to_retake(scans: Sequence[Scan], session: ReadingSessionId) -> Sequence[PhotoToRetake]:
    """Return the photos of a session to take again, in the order of the passage."""
    reasons: dict[ScanId, RetakeReason] = {}
    for entry, reason in flaws(placed_pages(scans, session, cache(word_runs))):
        if reason == "unreadable":
            reasons[entry.given_by] = reason
        else:
            _ = reasons.setdefault(entry.given_by, reason)
    return [PhotoToRetake(scan, reason) for scan, reason in reasons.items()]


def photos_not_used(scans: Sequence[Scan], session: ReadingSessionId) -> Sequence[ScanId]:
    """Return the photos of a session with pages, none of which the passage takes from them."""
    used = {entry.given_by for entry in placed_pages(scans, session, cache(word_runs))}
    return [
        scan.id for scan in scans if scan.session == session and scan.pages and scan.id not in used
    ]


@dataclass(frozen=True, slots=True)
class PageOfPhoto:
    """What a passage takes from one page of a photo."""

    is_given: bool
    # By `told_number` and `told_on_photo`, also where another photo gives the page.
    number: int | None
    # Only of a page that the photo gives.
    reason: RetakeReason | None


@dataclass(frozen=True, slots=True)
class PagesOfPhoto:
    """The pages of one photo, the left one first."""

    scan: ScanId
    pages: Sequence[PageOfPhoto]


def has_certain_number(entry: Placed) -> bool:
    """Whether a readable page shows the number of a page that is readable itself."""
    is_readable = entry.page.legibility != "poor" and not entry.has_poor_number
    return entry.page.number is not None and is_readable


def two_sided_pages(placed: Sequence[Placed]) -> Sequence[Placed]:
    """The pages that lie on the left of one photo of two pages and on the right of another.

    Two pages were taken as one there, mostly by a number that was misread on
    both, so its number holds for one of them at most. The same goes for the two
    pages of one photo that became one, unless a readable page shows the number.
    """
    shown_by = Counter(photo for entry in placed for photo in entry.photos)

    def is_two_sided(entry: Placed) -> bool:
        sides = {position for photo, position in entry.shown_at if shown_by[photo] > 1}
        is_whole_photo = len(entry.shown_at) > len(entry.photos)
        return len(sides) > 1 or (is_whole_photo and not has_certain_number(entry))

    return [entry for entry in placed if is_two_sided(entry)]


def told_number(
    entry: Placed,
    readable: Sequence[Placed],
    confirmed: Sequence[Placed],
    two_sided: Sequence[Placed],
) -> int | None:
    """The number by which a reader is told of a page, from the pages whose number is certain.

    A readable page with a number of its own comes before one with a confirmed
    number.
    """
    if entry in two_sided:
        return None
    if entry in readable:
        return entry.page.number
    number = number_from_photo(entry, readable) or number_from_photo(entry, confirmed)
    return number if number is not None and number > 0 else None


def confirmed_pages(
    placed: Sequence[Placed], readable: Sequence[Placed], two_sided: Sequence[Placed]
) -> Sequence[Placed]:
    """The pages with a number read on an unreadable page that another page confirms.

    The number of an unreadable page is often wrong, also where a readable
    photo of the page has it from there. The page beside it on a photo confirms
    it, also an unreadable one, or a readable page photographed directly before
    or after it. Two pages of one photo whose numbers do not fit each other are
    both left out. A page on two photos that one of them confirms counts on the
    other one too.
    """
    unsure = [
        entry
        for entry in placed
        if entry.page.number is not None
        and entry not in readable
        and entry not in two_sided
        and number_from_photo(entry, readable) in (None, entry.page.number)
    ]
    in_order = sorted(placed, key=lambda entry: entry.place)
    likely = [
        entry
        for entry in unsure
        if fits_facing_page([*readable, *unsure], entry)
        or any(
            entry in pair and fits_photo_order([each for each in pair if each in readable], entry)
            for pair in pairwise(in_order)
        )
    ]
    return [
        entry
        for entry in likely
        if all(number_from_photo(entry, [other]) in (None, entry.page.number) for other in likely)
    ]


def told_on_photo(scan: Scan, position: int, number: int | None) -> int | None:
    """The number told of a page on one photo, given the one told of the page of the passage.

    The passage can take pages of two spreads as one, by a misread number or by
    a retake. The readable numbers on the photo itself then say otherwise.
    """
    shown = {
        place: page.number
        for place, page in enumerate(scan.pages, 1)
        if page.number is not None and page.legibility != "poor"
    }
    following = {beside + position - place for place, beside in shown.items() if place != position}
    if number is None or not following or number in following:
        return number
    if position in shown:
        return None
    # No page comes before the first.
    return next((each for each in following if each > 0), None)


def pages_of_photos(scans: Sequence[Scan], session: ReadingSessionId) -> Sequence[PagesOfPhoto]:
    """Return what each photo of a session with pages gives, in the order of the photos."""
    placed = placed_pages(scans, session, cache(word_runs))
    # Each page of each photo is one page of the passage.
    entries = {shown: entry for entry in placed for shown in entry.shown_at}
    reasons: dict[tuple[ScanId, int], RetakeReason] = {
        (entry.given_by, entry.position): reason for entry, reason in flaws(placed)
    }
    two_sided = two_sided_pages(placed)
    readable = [entry for entry in placed if has_certain_number(entry) and entry not in two_sided]
    confirmed = confirmed_pages(placed, readable, two_sided)

    def page_of(scan: Scan, position: int) -> PageOfPhoto:
        entry = entries[(scan.id, position)]
        is_given = (entry.given_by, entry.position) == (scan.id, position)
        number = told_on_photo(scan, position, told_number(entry, readable, confirmed, two_sided))
        return PageOfPhoto(is_given, number, reasons.get((scan.id, position)))

    own = [scan for scan in scans if scan.session == session and scan.pages]
    return [
        PagesOfPhoto(
            scan.id, [page_of(scan, position) for position in range(1, len(scan.pages) + 1)]
        )
        for scan in sorted(own, key=lambda scan: (scan.taken_at, scan.id))
    ]


@dataclass(frozen=True, slots=True)
class MissingPages:
    """Pages between two page numbers of a passage that no photo shows."""

    after: int
    before: int
    count: int


@dataclass(frozen=True, slots=True)
class Between:
    """The numbers of the numbered pages photographed before and after a page without one."""

    after: int
    before: int


def gaps(placed: Sequence[Placed]) -> Sequence[MissingPages]:
    """Where the numbers of placed pages say that one or two are missing, in the order of the book.

    A larger jump is mostly a number that was read wrongly. A page without a
    number, or with a stray one, may be one of the missing pages.
    """
    numbered, unnumbered = pages_by_number(placed)
    bounds = bounds_of(numbered, unnumbered)
    spare = spare_room(numbered, bounds)
    # More pages than there is room for: the photos are not in the order of the book.
    if any(room < 0 for room in spare.values()):
        return []
    # Numbers that lie far apart place no page, and nothing places one before or after them all.
    unknown = [
        place for place in unnumbered if place not in bounds or spare[bounds[place]] > MOST_MISSING
    ]
    strays = strays_of(numbered)
    found: list[MissingPages] = []
    in_book = sorted(numbered, key=lambda each: (each[0], each[1].place))
    for (after, first), (before, second) in pairwise(in_book):
        # A photo shows two facing pages, so none is between them.
        if first.photos.keys() & second.photos.keys():
            continue
        start, end = sorted((first.place, second.place))
        if any(entry.number_in_doubt and start < entry.place < end for entry in placed):
            continue
        fillers = {place for place in (*unnumbered, *strays) if start < place < end}
        fillers.update(
            place
            for place, between in bounds.items()
            if between.after <= after and before <= between.before
        )
        count = before - after - 1 - len(fillers)
        if 0 < count <= MOST_MISSING and not any(place > end for place in unknown):
            found.append(MissingPages(after, before, count))
    return found


def bounds_of(
    numbered: Sequence[tuple[int, Placed]], unnumbered: Sequence[int]
) -> Mapping[int, Between]:
    """For each page without a number, the numbers photographed around it, where there are both."""
    in_order = sorted(numbered, key=lambda each: each[1].place)
    bounds: dict[int, Between] = {}
    for place in unnumbered:
        earlier = [number for number, entry in in_order if entry.place < place]
        later = [number for number, entry in in_order if entry.place > place]
        if earlier and later:
            bounds[place] = Between(earlier[-1], later[0])
    return bounds


def spare_room(
    numbered: Sequence[tuple[int, Placed]], bounds: Mapping[int, Between]
) -> Mapping[Between, int]:
    """For the numbers around pages without one, the room that those pages leave."""
    return {
        between: between.before
        - between.after
        - 1
        - sum(between.after < number < between.before for number, _ in numbered)
        - sharing
        for between, sharing in Counter(bounds.values()).items()
    }


def strays_of(numbered: Sequence[tuple[int, Placed]]) -> Sequence[int]:
    """The places of the pages whose number no other page comes near: it may be read wrongly."""
    numbers = [number for number, _ in numbered]
    return [
        entry.place
        for number, entry in numbered
        if all(abs(number - other) > MOST_MISSING + 1 for other in numbers if other != number)
    ]


def without_poor_numbers(scan: Scan) -> Scan:
    """The photo, without the number of a page that is unreadable: it is often wrong."""
    pages = [
        replace(page, number=None) if page.legibility == "poor" else page for page in scan.pages
    ]
    return replace(scan, pages=pages)


def pages_by_number(placed: Sequence[Placed]) -> tuple[list[tuple[int, Placed]], list[int]]:
    """Each page that has a number, with it, and the places of the others.

    A page beside a numbered one on a photo has the number before or after it,
    also where the photo does not show it.
    """
    printed = [entry for entry in placed if entry.page.number is not None]
    numbered: list[tuple[int, Placed]] = []
    unnumbered: list[int] = []
    for entry in placed:
        number = entry.page.number or number_from_photo(entry, printed)
        if number is None:
            unnumbered.append(entry.place)
        else:
            numbered.append((number, entry))
    return numbered, unnumbered


def number_from_photo(entry: Placed, printed: Sequence[Placed]) -> int | None:
    """The number of a page by its side of a numbered page on the same photo."""
    for photo, position in entry.photos.items():
        for anchor in printed:
            if photo in anchor.photos and anchor.page.number is not None:
                return anchor.page.number + position - anchor.photos[photo]
    return None


def words_per_minute(session: StoppedReadingSession, words: int) -> int | None:
    """Return the reading speed, or None where there is no time or no word."""
    minutes = timer_time(session) / timedelta(minutes=1)
    if not minutes or not words:
        return None
    return round(words / minutes)
