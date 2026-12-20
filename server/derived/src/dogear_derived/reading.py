"""Derived values of one reading session."""

from datetime import UTC, timedelta

from dogear_domain.reading import AwaitingSummary, Completed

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
