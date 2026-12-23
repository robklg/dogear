"""Derived values of reading sessions.

The values of pages take every scan that one reader made of one book, and the
moments at which the reader finished that book.
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from functools import cache
from itertools import groupby

from dogear_domain.identifiers import ReadingSessionId, ScanId
from dogear_domain.reading import AwaitingSummary, Completed, Page, Scan, text_words, word_runs

type StoppedReadingSession = AwaitingSummary | Completed
# Gives the runs of words of a text.
type Runs = Callable[[str], frozenset[str]]

# Two pages that share this much of the shorter one's runs of words are one page.
SAME_SHARE = 0.8
# Under this many words a page has too few runs to compare.
SHORT_PAGE = 30
# Fewer new words in a row, on a page read before, are a difference between two readings.
NEW_STRETCH = 3


def reading_time(session: StoppedReadingSession) -> timedelta:
    """Return how long the reader read.

    A stop before the start is a fault (SES-002), and so is a moment without
    a time zone: it would be read in the time zone of the machine.
    """
    moments = (session.started_at, session.stopped_at)
    if any(moment.utcoffset() is None for moment in moments):
        raise ValueError(f"reading session {session.id} has a moment without a time zone")
    # Two moments of one time zone subtract as the clock on the wall shows
    # them, which is an hour off across a change of daylight saving time.
    read = session.stopped_at.astimezone(UTC) - session.started_at.astimezone(UTC)
    if read < timedelta(0):
        raise ValueError(f"reading session {session.id} stopped before it started")
    return read


@dataclass(frozen=True, slots=True)
class Placed:
    """A page of a passage, at the place among the photos where it was first photographed."""

    place: int
    # The photos that show the page, each with the place of the page on it.
    photos: Mapping[ScanId, int]
    page: Page


def runs_of(page: Page, runs: Runs) -> frozenset[str]:
    """The runs of words of a page, none where its text is absent."""
    return runs(page.text) if page.text is not None else frozenset()


def shares_text(one: Page, other: Page, runs: Runs) -> bool:
    """Whether two pages hold the text of one page.

    A short page has too few runs of words to compare, so only an equal text
    counts for it.
    """
    if one.digest == other.digest:
        return True
    if min(one.words, other.words) < SHORT_PAGE:
        return False
    ours, theirs = runs_of(one, runs), runs_of(other, runs)
    # By words: a page that repeats itself has few runs of its own, also when it is long.
    shorter = ours if one.words <= other.words else theirs
    return len(shorter) > 0 and len(ours & theirs) >= SAME_SHARE * len(shorter)


def same_page(one: Page, other: Page, runs: Runs) -> bool:
    if one.number is not None and other.number is not None:
        return one.number == other.number
    return shares_text(one, other, runs)


def placed_pages(scans: Sequence[Scan], session: ReadingSessionId, runs: Runs) -> list[Placed]:
    """The pages of a session, each once, in the order of the photos.

    Of the photos of one page, the one that was taken last gives the page, and
    a number that it lacks stays.
    """
    placed: list[Placed] = []
    place = 0
    for scan in sorted(scans, key=lambda scan: (scan.taken_at, scan.id)):
        if scan.session != session:
            continue
        for position, page in enumerate(scan.pages):
            place += 1
            earlier = [
                entry
                for entry in placed
                if scan.id not in entry.photos and same_page(entry.page, page, runs)
            ]
            # A page without a number can match pages of several numbers. It replaces one.
            numbers = [entry.page.number for entry in earlier if entry.page.number is not None]
            number = page.number or (numbers[-1] if numbers else None)
            earlier = [entry for entry in earlier if entry.page.number in (None, number)]
            photos = {scan.id: position}
            for entry in earlier:
                photos.update(entry.photos)
            first = min((entry.place for entry in earlier), default=place)
            placed = [entry for entry in placed if entry not in earlier]
            placed.append(Placed(first, photos, replace(page, number=number)))
    return sorted(placed, key=lambda entry: entry.place)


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


def uncovered_words(words: Sequence[str], known: frozenset[str]) -> int:
    """Count the words that no known run covers, in stretches of `NEW_STRETCH` or more."""
    covered = [False] * len(words)
    for start in range(len(words) - 2):
        if " ".join(words[start : start + 3]) in known:
            covered[start : start + 3] = [True] * 3
    stretches = (len(list(group)) for is_covered, group in groupby(covered) if not is_covered)
    return sum(stretch for stretch in stretches if stretch >= NEW_STRETCH)


def new_words(page: Page, before: Sequence[Page], runs: Runs) -> int:
    """Return the words of a page that none of the pages before it holds."""
    # Pages of two numbers are two pages, whatever they hold.
    related = [other for other in before if same_page(page, other, runs)]
    if not related:
        return page.words
    # What a page without its text held is unknown, so nothing of it counts again.
    if page.text is None or any(other.text is None for other in related):
        return 0
    known = frozenset[str]().union(*(runs_of(other, runs) for other in related))
    return uncovered_words(text_words(page.text), known)


def handed_in_at(entry: Placed, scans: Mapping[ScanId, Scan]) -> datetime | None:
    """When the first photo of a page was handed in, or None while the session is unfinished."""
    moments = [scans[photo].handed_in_at for photo in entry.photos]
    return min((moment for moment in moments if moment is not None), default=None)


def counted_words(
    scans: Sequence[Scan], finishes: Sequence[datetime], session: ReadingSessionId
) -> Sequence[int]:
    """Return the words that each page of a session adds.

    A page counts once between two finishes of the book, so a page that ends
    one session and starts the next adds only what was not read of it. What
    was handed in before counts first, and what is unfinished counts for no
    other session. So a session that is handed in later, or a photo that
    arrives later, changes no count that a reader has seen.
    """
    # The runs of each text are worked out once for one calculation.
    runs = cache(word_runs)
    by_id = {scan.id: scan for scan in scans}

    def read_through(stopped_at: datetime) -> int:
        return sum(finished < stopped_at for finished in finishes)

    # Every scan of a session has the stop of that session.
    own = {read_through(scan.stopped_at) for scan in scans if scan.session == session}
    others = [
        scan for scan in scans if scan.session != session and read_through(scan.stopped_at) in own
    ]

    @cache
    def pages_before(moment: datetime | None) -> Sequence[Page]:
        """The pages of the other sessions that were handed in before the moment, or at all."""
        before = [
            scan
            for scan in others
            if scan.handed_in_at is not None
            and (moment is None or (scan.handed_in_at, scan.session) < (moment, session))
        ]
        return [
            entry.page
            for other in dict.fromkeys(scan.session for scan in before)
            for entry in ordered(placed_pages(before, other, runs))
        ]

    # The pages of one session are each there once, so they are compared with those of others only.
    return [
        new_words(entry.page, pages_before(handed_in_at(entry, by_id)), runs)
        for entry in ordered(placed_pages(scans, session, runs))
    ]


@dataclass(frozen=True, slots=True)
class ReadCount:
    """What counts for a reading session: the words, and the pages that add them."""

    words: int
    pages: int


def read_count(
    scans: Sequence[Scan], finishes: Sequence[datetime], session: ReadingSessionId
) -> ReadCount:
    """Return what counts for a session."""
    added = counted_words(scans, finishes, session)
    return ReadCount(words=sum(added), pages=sum(words > 0 for words in added))


def last_page(scans: Sequence[Scan], session: ReadingSessionId) -> int | None:
    """Return the highest page number that was read in a session."""
    numbers = (
        page.number
        for scan in scans
        if scan.session == session
        for page in scan.pages
        if page.number is not None
    )
    return max(numbers, default=None)


def words_per_minute(session: StoppedReadingSession, words: int) -> int | None:
    """Return the reading speed, or None where there is no time or no word."""
    minutes = reading_time(session) / timedelta(minutes=1)
    if not minutes or not words:
        return None
    return round(words / minutes)
