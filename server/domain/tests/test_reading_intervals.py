from collections.abc import Sequence
from datetime import UTC, date, datetime, timedelta, timezone
from itertools import permutations
from uuid import UUID

import pytest
from hypothesis import given
from hypothesis import strategies as st

from dogear_domain.identifiers import AccountId, BookId, ReadingSessionId, ScanId, SummaryId
from dogear_domain.reading import (
    SCAN_LIMIT,
    AwaitingSummary,
    Completed,
    CompletedWithoutSummary,
    GivenInterval,
    Pause,
    Reading,
    ReadingInterval,
    ReadingSession,
    ReadPage,
    Scan,
    StatedReadingTime,
    complete_with_summary,
    complete_without_summary,
    dated,
    intervals_of,
    last_stop_of,
    may_scan,
    new_scan,
    record_timer,
    start_reading,
    state_reading_time,
    stop_reading,
)
from dogear_domain.rejection import Rejected

SESSION = ReadingSessionId(UUID(int=1))
READER = AccountId(UUID(int=2))
BOOK = BookId(UUID(int=3))
SUMMARY = SummaryId(UUID(int=4))
START = datetime(2026, 3, 14, 16, 0, tzinfo=UTC)
TEXT = "A fox outwits a crow."


def at(minutes: float) -> datetime:
    return START + timedelta(minutes=minutes)


def started(start: datetime = START) -> Reading:
    return dated(start_reading(SESSION, READER, BOOK, at=start))


def given_interval(start: float, stop: float | None = None) -> GivenInterval:
    return GivenInterval(at(start), None if stop is None else at(stop))


def recorded(session: ReadingSession, *given: GivenInterval) -> Reading | AwaitingSummary:
    result = record_timer(session, given)
    assert not isinstance(result, Rejected)
    return result


def spans(session: ReadingSession) -> list[tuple[datetime, datetime]]:
    return [(each.started_at, each.stopped_at) for each in intervals_of(session)]


def read_on() -> Reading | AwaitingSummary:
    """Ten minutes, a pause, and reading on since minute 20."""
    return recorded(started(), given_interval(0, 10), given_interval(20))


def paused_twice() -> AwaitingSummary:
    result = recorded(started(), given_interval(0, 10), given_interval(20, 25))
    assert isinstance(result, AwaitingSummary)
    return result


@pytest.mark.requirement("SES-001")
def test_a_reader_stops_reads_on_stops_and_hands_in() -> None:
    stopped = stop_reading(started(), at=at(10))
    assert isinstance(stopped, AwaitingSummary)

    reading = recorded(stopped, given_interval(0, 10), given_interval(20))
    assert isinstance(reading, Reading)

    again = stop_reading(reading, at=at(25))
    assert isinstance(again, AwaitingSummary)
    completed = complete_with_summary(again, SUMMARY, TEXT, at=at(26))

    assert isinstance(completed, Completed)
    assert (completed.started_at, completed.stopped_at) == (START, at(25))
    assert completed.pauses == (Pause(at(10), at(20), date(2026, 3, 14)),)
    assert spans(completed) == [(START, at(10)), (at(20), at(25))]


@pytest.mark.requirement("SES-001")
def test_a_completed_reading_session_takes_no_reading_intervals() -> None:
    completed = complete_without_summary(paused_twice(), at=at(30))
    assert isinstance(completed, CompletedWithoutSummary)

    result = record_timer(completed, [given_interval(0, 10)])

    assert result == Rejected("reading_session_completed")


@pytest.mark.parametrize(
    "given_list",
    [
        pytest.param([], id="no interval"),
        pytest.param([given_interval(1, 10)], id="another first start"),
        pytest.param([given_interval(0, -1)], id="a stop before its start"),
        pytest.param([given_interval(0, 10), given_interval(9, 12)], id="a start before a stop"),
        pytest.param([given_interval(0), given_interval(9, 12)], id="no stop before the last"),
    ],
)
@pytest.mark.requirement("SES-002")
def test_reading_intervals_out_of_order_are_refused(given_list: list[GivenInterval]) -> None:
    result = record_timer(started(), given_list)

    assert result == Rejected("reading_intervals_out_of_order")


@pytest.mark.requirement("SES-002")
def test_an_interval_of_no_length_and_a_pause_of_no_length_are_taken() -> None:
    session = recorded(
        started(), given_interval(0, 0), given_interval(5, 10), given_interval(10, 12)
    )

    assert spans(session) == [(START, START), (at(5), at(10)), (at(10), at(12))]


@pytest.mark.requirement("SES-002")
def test_a_stop_from_before_the_timer_was_started_again_is_outdated() -> None:
    # From a device that knows only the first reading interval. Its app takes this answer as done.
    assert stop_reading(read_on(), at=at(19)) == Rejected("reading_session_not_reading")
    assert stop_reading(read_on(), at=at(5)) == Rejected("reading_session_not_reading")
    assert stop_reading(read_on(), at=at(-1)) == Rejected("reading_session_stopped_before_start")


@pytest.mark.requirement("SES-002")
def test_a_hand_in_before_the_last_stop_is_refused() -> None:
    assert complete_with_summary(paused_twice(), SUMMARY, TEXT, at=at(24)) == Rejected(
        "summary_written_before_stop"
    )
    assert complete_without_summary(paused_twice(), at=at(24)) == Rejected(
        "reading_session_completed_before_stop"
    )


@pytest.mark.requirement("SES-003")
def test_the_same_list_twice_changes_nothing() -> None:
    session = paused_twice()

    assert recorded(session, given_interval(0, 10), given_interval(20, 25)) is session


@pytest.mark.requirement("SES-003")
def test_a_stop_that_equals_an_earlier_one_is_a_repeat() -> None:
    session = read_on()

    assert stop_reading(session, at=at(10)) is session
    assert stop_reading(paused_twice(), at=at(10)) == paused_twice()


@pytest.mark.requirement("SES-017")
def test_a_late_older_list_does_not_start_the_timer_again() -> None:
    session = paused_twice()

    assert recorded(session, given_interval(0, 10), given_interval(20)) is session
    assert recorded(session, given_interval(0)) is session


@pytest.mark.requirement("SES-017")
def test_two_devices_with_overlapping_intervals_count_the_time_once() -> None:
    session = recorded(started(), given_interval(0, 10), given_interval(20, 30))

    session = recorded(session, given_interval(0, 5), given_interval(25, 40))

    assert spans(session) == [(START, at(10)), (at(20), at(40))]


@pytest.mark.requirement("SES-017")
def test_intervals_that_only_touch_stay_two() -> None:
    session = recorded(started(), given_interval(0, 10))

    session = recorded(session, given_interval(0, 10), given_interval(10, 12))

    assert spans(session) == [(START, at(10)), (at(10), at(12))]


@pytest.mark.requirement("SES-017")
def test_a_running_start_before_the_last_stop_falls_away() -> None:
    session = recorded(started(), given_interval(0, 30))

    result = recorded(session, given_interval(0, 10), given_interval(20))

    assert result is session


@pytest.mark.requirement("SES-017")
def test_the_earlier_of_two_running_starts_holds() -> None:
    later = recorded(started(), given_interval(0, 10), given_interval(25))

    session = recorded(later, given_interval(0, 10), given_interval(20))

    assert isinstance(session, Reading)
    assert session.pauses == (Pause(at(10), at(20), date(2026, 3, 14)),)
    assert recorded(session, given_interval(0, 10), given_interval(25)) is session


# Each list is one that a device can send: minutes after the start, in order.
given_lists = st.tuples(
    st.lists(st.integers(min_value=0, max_value=30), min_size=1, max_size=7), st.booleans()
).map(lambda drawn: device_list(drawn[0], runs=drawn[1]))


def device_list(steps: list[int], *, runs: bool) -> list[GivenInterval]:
    moments = [sum(steps[1 : index + 1]) for index in range(len(steps))]
    pairs = [given_interval(*moments[index : index + 2]) for index in range(0, len(moments), 2)]
    if runs and pairs[-1].stopped_at is not None:
        pairs[-1] = GivenInterval(pairs[-1].started_at, None)
    return pairs


def recorded_in_order(lists: Sequence[list[GivenInterval]]) -> Reading | AwaitingSummary:
    session: Reading | AwaitingSummary = started()
    for each in lists:
        session = recorded(session, *each)
    return session


# A running start counts no time yet, and of two the earlier holds, so which one is kept
# can depend on the order. The time of the ended reading intervals cannot.
@pytest.mark.requirement("SES-017")
@given(st.lists(given_lists, min_size=1, max_size=3))
def test_the_recorded_time_does_not_depend_on_the_order_of_the_lists(
    lists: list[list[GivenInterval]],
) -> None:
    results: list[Sequence[ReadingInterval]] = []
    for order in permutations(lists):
        session = recorded_in_order(order)
        assert recorded(session, *order[-1]) is session
        results.append(intervals_of(session))

    assert all(result == results[0] for result in results)


@pytest.mark.requirement("SES-017")
@given(st.lists(given_lists, min_size=1, max_size=3))
def test_lists_in_which_no_timer_runs_give_one_state_in_each_order(
    lists: list[list[GivenInterval]],
) -> None:
    ended = [[each for each in given_list if each.stopped_at is not None] for given_list in lists]
    stopped = [given_list for given_list in ended if given_list]
    results: list[Reading | AwaitingSummary] = []
    for order in permutations(stopped):
        session = recorded_in_order(order)
        for each in order:
            assert recorded(session, *each) is session
        results.append(session)

    assert all(result == results[0] for result in results)


@pytest.mark.parametrize("with_summary", [True, False])
@pytest.mark.requirement("SES-018")
def test_a_hand_in_ends_the_timer_that_another_device_left_running(*, with_summary: bool) -> None:
    session = read_on()

    completed = (
        complete_with_summary(session, SUMMARY, TEXT, at=at(30))
        if with_summary
        else complete_without_summary(session, at=at(30))
    )

    assert isinstance(completed, Completed | CompletedWithoutSummary)
    assert completed.stopped_at == at(10)
    assert completed.pauses == ()


@pytest.mark.requirement("SES-018")
def test_a_timer_without_an_ended_interval_is_not_handed_in() -> None:
    assert complete_with_summary(started(), SUMMARY, TEXT, at=at(30)) == Rejected(
        "reading_session_not_awaiting_summary"
    )
    assert complete_without_summary(started(), at=at(30)) == Rejected(
        "reading_session_not_awaiting_summary"
    )


@pytest.mark.requirement("SES-015")
def test_an_interval_after_midnight_has_the_next_day() -> None:
    zone = timezone(timedelta(hours=2))
    # 23:30 and 00:30 where the reader is, both on 14 March in UTC.
    start = datetime(2026, 3, 14, 23, 30, tzinfo=zone)
    again = datetime(2026, 3, 15, 0, 30, tzinfo=zone)
    given_list = [
        GivenInterval(start, start + timedelta(minutes=10)),
        GivenInterval(again, again + timedelta(minutes=10)),
    ]

    session = recorded(started(start), *given_list)
    repeated = recorded(
        session,
        *(GivenInterval(each.started_at.astimezone(UTC), each.stopped_at) for each in given_list),
    )

    assert [each.day for each in intervals_of(session)] == [date(2026, 3, 14), date(2026, 3, 15)]
    assert repeated is session


@pytest.mark.requirement("SES-015")
def test_the_day_of_a_running_interval_holds_when_its_stop_arrives_from_another_time_zone() -> None:
    # 23:30 on 14 March where the reader is, and 00:30 on 15 March an hour further east.
    start = datetime(2026, 3, 14, 23, 30, tzinfo=timezone(timedelta(hours=1)))
    elsewhere = start.astimezone(timezone(timedelta(hours=2)))
    first = GivenInterval(start - timedelta(hours=13), start - timedelta(hours=12))
    begun = started(first.started_at)
    reading = recorded(begun, first, GivenInterval(start, None))

    session = recorded(reading, first, GivenInterval(elsewhere, elsewhere + timedelta(minutes=20)))

    assert [each.day for each in intervals_of(session)] == [date(2026, 3, 14), date(2026, 3, 14)]


@pytest.mark.requirement("SES-015")
def test_a_reading_session_without_a_day_keeps_none_for_its_first_interval() -> None:
    old = start_reading(SESSION, READER, BOOK, at=START)

    session = recorded(old, given_interval(0, 10), given_interval(20, 25))

    assert [each.day for each in intervals_of(session)] == [None, date(2026, 3, 14)]


def test_the_intervals_and_the_last_stop_of_each_state() -> None:
    assert intervals_of(started()) == ()
    assert last_stop_of(started()) is None
    assert last_stop_of(read_on()) == at(10)
    assert last_stop_of(paused_twice()) == at(25)
    assert intervals_of(read_on()) == (ReadingInterval(START, at(10), date(2026, 3, 14)),)


@pytest.mark.requirement("SES-010")
def test_a_stated_time_is_at_most_that_of_the_intervals() -> None:
    session = recorded(started(), given_interval(0, 10), given_interval(70, 75))
    completed = complete_without_summary(session, at=at(80))
    assert isinstance(completed, CompletedWithoutSummary)

    assert state_reading_time(completed, 15, at(90)) == StatedReadingTime(SESSION, 15, at(90))
    assert state_reading_time(completed, 16, at(90)) == Rejected("reading_time_too_long")


@pytest.mark.requirement("SES-010")
def test_the_seconds_of_the_intervals_add_up_to_a_minute() -> None:
    seconds = 59 / 60
    session = recorded(started(), given_interval(0, seconds), given_interval(5, 5 + seconds))
    completed = complete_without_summary(session, at=at(10))
    assert isinstance(completed, CompletedWithoutSummary)

    assert isinstance(state_reading_time(completed, 1, at(20)), StatedReadingTime)


def scanned(session: ReadingSession) -> Scan:
    allowed = may_scan(session, 0)
    assert not isinstance(allowed, Rejected)
    read = [ReadPage(1, TEXT, "whole", "clear")]
    scan = new_scan(ScanId(UUID(int=9)), allowed, read, "model", at(30))
    assert not isinstance(scan, Rejected)
    return scan


@pytest.mark.requirement("SCAN-003")
def test_a_photo_is_taken_while_the_reader_reads_on() -> None:
    session = read_on()

    assert may_scan(session, SCAN_LIMIT - 1) is session
    assert scanned(session).stopped_at == at(10)


@pytest.mark.requirement("SCAN-003")
def test_no_photo_in_the_first_interval_and_none_beyond_the_bound() -> None:
    assert may_scan(started(), 0) == Rejected("reading_session_not_stopped")
    assert may_scan(read_on(), SCAN_LIMIT) == Rejected("scans_too_many")
