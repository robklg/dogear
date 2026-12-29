from dataclasses import replace
from datetime import UTC, datetime, timedelta, timezone, tzinfo
from uuid import UUID
from zoneinfo import ZoneInfo

import pytest
from hypothesis import example, given
from hypothesis import strategies as st

from dogear_derived.reading import book_starts, started_last, timer_time
from dogear_domain.identifiers import AccountId, BookId, ReadingSessionId, SummaryId
from dogear_domain.reading import (
    AwaitingSummary,
    Completed,
    CompletedWithoutSummary,
    FinishedBook,
    Reading,
    Summary,
    SummaryText,
)

START = datetime(2026, 3, 14, 16, 0, tzinfo=UTC)
MINUTE = timedelta(minutes=1)
HOUR = timedelta(hours=1)
# In this zone the clocks go forward at 01:00 UTC on 29 March 2026.
AMSTERDAM = ZoneInfo("Europe/Amsterdam")
BEFORE_THE_CLOCKS_GO_FORWARD = datetime(2026, 3, 29, 0, 30, tzinfo=UTC)

starts = st.timedeltas(min_value=timedelta(0), max_value=timedelta(days=5000)).map(
    lambda offset: START + offset
)
reading_times = st.timedeltas(min_value=timedelta(0), max_value=timedelta(hours=12))
# A device reports a moment with its offset to UTC; a zone has daylight saving time.
zones = st.one_of(
    st.integers(min_value=-12 * 60, max_value=14 * 60).map(
        lambda minutes: timezone(timedelta(minutes=minutes))
    ),
    st.timezones(),
)


def stopped(started_at: datetime, stopped_at: datetime) -> AwaitingSummary:
    return AwaitingSummary(
        id=ReadingSessionId(UUID(int=1)),
        reader=AccountId(UUID(int=2)),
        book=BookId(UUID(int=3)),
        started_at=started_at,
        stopped_at=stopped_at,
    )


@pytest.mark.requirement("SES-005")
def test_reading_time_runs_from_the_start_to_the_stop() -> None:
    session = stopped(START, START + 20 * MINUTE)

    assert timer_time(session) == 20 * MINUTE


@pytest.mark.requirement("SES-005")
def test_writing_the_summary_adds_no_timer_time() -> None:
    awaiting = stopped(START, START + 20 * MINUTE)
    completed = Completed(
        id=awaiting.id,
        reader=awaiting.reader,
        book=awaiting.book,
        started_at=awaiting.started_at,
        stopped_at=awaiting.stopped_at,
        summary=Summary(
            id=SummaryId(UUID(int=4)),
            text=SummaryText("A fox outwits a crow."),
            written_at=START + 25 * MINUTE,
        ),
    )

    assert timer_time(completed) == timer_time(awaiting)


@pytest.mark.requirement("SES-005")
@given(started_at=starts, read=reading_times, start_zone=zones, stop_zone=zones)
@example(
    started_at=BEFORE_THE_CLOCKS_GO_FORWARD, read=HOUR, start_zone=AMSTERDAM, stop_zone=AMSTERDAM
)
def test_reading_time_is_the_same_in_whatever_zone_a_moment_is_reported(
    started_at: datetime, read: timedelta, start_zone: tzinfo, stop_zone: tzinfo
) -> None:
    session = stopped(started_at.astimezone(start_zone), (started_at + read).astimezone(stop_zone))

    assert timer_time(session) == read


@pytest.mark.requirement("SES-005")
@given(started_at=starts, read=reading_times)
def test_reading_time_is_never_negative(started_at: datetime, read: timedelta) -> None:
    assert timer_time(stopped(started_at, started_at + read)) >= timedelta(0)


@pytest.mark.requirement("SES-005")
def test_a_stop_before_the_start_is_a_fault() -> None:
    session = stopped(START, START - MINUTE)

    with pytest.raises(ValueError, match="stopped before it started"):
        _ = timer_time(session)


@pytest.mark.requirement("SES-005")
@pytest.mark.parametrize(
    ("started_at", "stopped_at"),
    [
        (START.replace(tzinfo=None), START + HOUR),
        (START, (START + HOUR).replace(tzinfo=None)),
        (START.replace(tzinfo=None), (START + HOUR).replace(tzinfo=None)),
    ],
)
def test_a_moment_without_a_time_zone_is_a_fault(
    started_at: datetime, stopped_at: datetime
) -> None:
    """Such a moment would be read in the time zone of the machine."""
    with pytest.raises(ValueError, match="without a time zone"):
        _ = timer_time(stopped(started_at, stopped_at))


READER = AccountId(UUID(int=2))
FOX = BookId(UUID(int=3))
CROW = BookId(UUID(int=4))


def handed_in(day: int, book: BookId = FOX) -> CompletedWithoutSummary:
    """The reading session that stopped on day `day`, with that number as its identifier."""
    stopped_at = START + day * 24 * HOUR
    return CompletedWithoutSummary(
        id=ReadingSessionId(UUID(int=day)),
        reader=READER,
        book=book,
        started_at=stopped_at - 20 * MINUTE,
        stopped_at=stopped_at,
        completed_at=stopped_at,
    )


def finish(day: int, book: BookId = FOX) -> FinishedBook:
    return FinishedBook(READER, book, START + day * 24 * HOUR)


@pytest.mark.requirement("STAT-003")
def test_the_first_reading_session_of_a_book_is_its_start() -> None:
    first, second = handed_in(1), handed_in(2)

    assert book_starts([first, second], []) == {first.id}
    assert book_starts([], []) == frozenset()


@pytest.mark.requirement("STAT-003")
def test_two_books_in_turn_have_one_start_each() -> None:
    sessions = [handed_in(1), handed_in(2, CROW), handed_in(3), handed_in(4, CROW)]

    assert book_starts(sessions, []) == {sessions[0].id, sessions[1].id}


@pytest.mark.requirement("STAT-003")
def test_the_first_reading_session_after_a_finish_is_a_start_again() -> None:
    sessions = [handed_in(1), handed_in(3), handed_in(4)]

    assert book_starts(sessions, [finish(2)]) == {sessions[0].id, sessions[1].id}
    # Also where the book is finished once more later.
    assert book_starts(sessions, [finish(2), finish(5)]) == {sessions[0].id, sessions[1].id}
    assert book_starts(sessions, [finish(2, CROW)]) == {sessions[0].id}


@pytest.mark.requirement("STAT-003")
def test_two_finishes_without_a_reading_session_between_give_one_start() -> None:
    sessions = [handed_in(1), handed_in(4), handed_in(5)]

    assert book_starts(sessions, [finish(2), finish(3)]) == {sessions[0].id, sessions[1].id}


@pytest.mark.requirement("STAT-003")
def test_a_stop_at_the_moment_of_the_finish_comes_after_it() -> None:
    sessions = [handed_in(1), handed_in(2), handed_in(3)]

    assert book_starts(sessions, [finish(2)]) == {sessions[0].id, sessions[1].id}


@pytest.mark.requirement("STAT-003")
def test_the_order_of_the_stops_tells_the_start_not_that_of_the_hand_ins() -> None:
    first, second = handed_in(1), handed_in(2)

    assert book_starts([second, first], []) == {first.id}


@pytest.mark.requirement("STAT-013")
def test_the_reading_session_that_started_last_is_found_handed_in_or_not() -> None:
    earlier = handed_in(1)
    running = Reading(ReadingSessionId(UUID(int=9)), READER, CROW, earlier.started_at + HOUR)

    assert started_last([running, earlier]) == running
    assert started_last([]) is None


@pytest.mark.requirement("STAT-013")
def test_of_two_that_started_at_once_the_higher_identifier_is_the_last() -> None:
    first = handed_in(1)
    second = replace(first, id=ReadingSessionId(UUID(int=2)))

    assert started_last([second, first]) == second
    assert started_last([first, second]) == second
