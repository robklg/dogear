from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest

from dogear_derived.reading import bookmarks
from dogear_domain.identifiers import AccountId, BookId, ReadingSessionId, SummaryId
from dogear_domain.reading import (
    Completed,
    CompletedWithoutSummary,
    FinishedBook,
    HandedInReadingSession,
    Summary,
    SummaryText,
)

START = datetime(2026, 3, 1, 16, 0, tzinfo=UTC)
DAY = timedelta(days=1)
MINUTE = timedelta(minutes=1)
READER = AccountId(UUID(int=1))
FOX = BookId(UUID(int=10))
CROW = BookId(UUID(int=11))


def session(
    nth: int,
    day: int,
    book: BookId = FOX,
    *,
    summary: bool = True,
    handed_in_day: int | None = None,
) -> HandedInReadingSession:
    """Reading session `nth`, which stopped on that day."""
    stopped_at = START + day * DAY
    handed_in = START + (day if handed_in_day is None else handed_in_day) * DAY + MINUTE
    values = (ReadingSessionId(UUID(int=100 + nth)), READER, book, stopped_at - 20 * MINUTE)
    if not summary:
        return CompletedWithoutSummary(*values, stopped_at=stopped_at, completed_at=handed_in)
    written = Summary(SummaryId(UUID(int=200 + nth)), SummaryText("A fox."), handed_in)
    return Completed(*values, stopped_at=stopped_at, summary=written)


def finished(at: datetime, book: BookId = FOX) -> FinishedBook:
    return FinishedBook(READER, book, at)


@pytest.mark.requirement("SES-009")
def test_no_handed_in_reading_session_gives_no_bookmark() -> None:
    assert bookmarks([], [finished(START)]) == {}


@pytest.mark.requirement("SES-009")
@pytest.mark.parametrize("summary", [True, False], ids=["with a summary", "without one"])
def test_a_handed_in_reading_session_is_the_bookmark(*, summary: bool) -> None:
    only = session(1, day=1, summary=summary)

    assert bookmarks([only], []) == {FOX: only}


@pytest.mark.requirement("SES-009")
def test_the_reading_session_that_stopped_last_counts_not_the_one_handed_in_last() -> None:
    earlier = session(1, day=1, handed_in_day=5)
    later = session(2, day=2)

    for order in ([earlier, later], [later, earlier]):
        assert bookmarks(order, []) == {FOX: later}


@pytest.mark.requirement("SES-009")
@pytest.mark.parametrize(
    ("finish", "stays"),
    [(-MINUTE, True), (timedelta(0), True), (MINUTE, False)],
    ids=["finished before the stop", "finished at the stop", "finished after the stop"],
)
def test_a_finished_book_starts_afresh(finish: timedelta, *, stays: bool) -> None:
    only = session(1, day=1)

    assert bookmarks([only], [finished(only.stopped_at + finish)]) == ({FOX: only} if stays else {})


@pytest.mark.requirement("SES-009")
def test_only_the_last_finish_counts() -> None:
    before = session(1, day=1)
    between = session(2, day=3)
    finishes = [finished(START + 4 * DAY), finished(START + 2 * DAY)]

    assert bookmarks([before, between], finishes) == {}
    after = session(3, day=5)
    assert bookmarks([before, between, after], finishes) == {FOX: after}


@pytest.mark.requirement("SES-009")
def test_each_book_has_its_own_bookmark() -> None:
    fox = session(1, day=1)
    crow = session(2, day=2, book=CROW)

    assert bookmarks([fox, crow], [finished(START + 3 * DAY, CROW)]) == {FOX: fox}
    assert bookmarks([fox, crow], []) == {FOX: fox, CROW: crow}
