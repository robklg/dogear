"""The wait before work that failed is tried again."""

from datetime import timedelta

LONGEST_RETRY_DELAY = timedelta(hours=1)


def retry_delay(attempts: int, first: timedelta) -> timedelta:
    """The wait before the next attempt doubles with every failure, up to a limit."""
    delay = first
    for _ in range(attempts):
        delay *= 2
        if delay >= LONGEST_RETRY_DELAY:
            break
    return min(delay, LONGEST_RETRY_DELAY)
