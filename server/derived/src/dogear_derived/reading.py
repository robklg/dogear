"""Derived values of reading sessions.

The values of pages take every scan that one reader made of one book, and the
moments at which the reader finished that book.
"""

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta

from dogear_domain.identifiers import ReadingSessionId
from dogear_domain.reading import AwaitingSummary, Completed, Scan

type StoppedReadingSession = AwaitingSummary | Completed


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


def words_read(
    scans: Sequence[Scan], finishes: Sequence[datetime], session: ReadingSessionId
) -> int:
    """Return the words that count for a session.

    A page number counts once between two finishes of the book, so a page that
    is photographed twice, or ends one session and starts the next, adds
    nothing. A page without a number counts once in its session. Of the photos
    of one page in a session, the one that was taken last counts.
    """
    counted: dict[tuple[object, ...], tuple[ReadingSessionId, int]] = {}
    for scan in sorted(scans, key=lambda scan: (scan.taken_at, scan.id)):
        read_through = sum(finished < scan.stopped_at for finished in finishes)
        for page in scan.pages:
            key = (
                (read_through, page.number)
                if page.number is not None
                else (scan.session, page.digest)
            )
            if key not in counted or counted[key][0] == scan.session:
                counted[key] = (scan.session, page.words)
    return sum(words for counted_in, words in counted.values() if counted_in == session)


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
