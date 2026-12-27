"""What the derived values take from a reading session with several reading intervals."""

from datetime import UTC, date, datetime, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

import pytest
from hypothesis import given
from hypothesis import strategies as st

from dogear_derived.challenges import (
    Attempt,
    IntervalRead,
    SessionRead,
    SoFar,
    entry_of,
    of_the_run,
    progress_of,
)
from dogear_derived.reading import time_of_days, timer_time
from dogear_derived.score import DayDone, Done, Part, score
from dogear_derived.statistics import DayRead, days_read, minutes_of_days
from dogear_derived.streak import brings_to_streak_day, makes_streak_day
from dogear_domain.challenges import ChallengeAnswer, ChallengeKind, ChallengeOffer
from dogear_domain.identifiers import (
    AccountId,
    BookId,
    ChallengeId,
    ReadingSessionId,
)
from dogear_domain.reading import (
    AwaitingSummary,
    CompletedWithoutSummary,
    Pause,
    Reading,
)

READER = AccountId(UUID(int=1))
BOOK = BookId(UUID(int=2))
SESSION = ReadingSessionId(UUID(int=3))
MINUTE = timedelta(minutes=1)
DAY = timedelta(days=1)
START = datetime(2026, 3, 14, 16, 0, tzinfo=UTC)
FIRST = date(2026, 3, 14)


def session(
    *lengths: int, days: tuple[int, ...] = (), dated: bool = True
) -> CompletedWithoutSummary:
    """One reading interval for each length in minutes, an hour apart, on the days given."""
    offsets = days or (0,) * len(lengths)
    starts = [
        START + offset * DAY + place * 6 * 60 * MINUTE for place, offset in enumerate(offsets)
    ]
    stops = [start + length * MINUTE for start, length in zip(starts, lengths, strict=True)]
    pauses = tuple(
        Pause(stops[place], starts[place + 1], FIRST + offsets[place + 1] * DAY)
        for place in range(len(lengths) - 1)
    )
    return CompletedWithoutSummary(
        SESSION,
        READER,
        BOOK,
        starts[0],
        stopped_at=stops[-1],
        completed_at=stops[-1],
        day=FIRST + offsets[0] * DAY if dated else None,
        pauses=pauses,
    )


@pytest.mark.requirement("SES-005")
def test_the_time_of_the_timer_is_the_sum_without_the_pauses() -> None:
    assert timer_time(session(10, 5)) == 15 * MINUTE


@pytest.mark.requirement("SES-005")
def test_a_running_interval_is_not_in_the_time_of_the_timer() -> None:
    running = Reading(
        SESSION,
        READER,
        BOOK,
        START,
        pauses=(Pause(START + 10 * MINUTE, START + 20 * MINUTE, FIRST),),
    )

    assert timer_time(running) == 10 * MINUTE
    assert timer_time(Reading(SESSION, READER, BOOK, START)) == timedelta(0)


@pytest.mark.requirement("SES-005")
def test_the_sum_over_a_change_of_daylight_saving_time_counts_the_time_that_passed() -> None:
    zone = ZoneInfo("Europe/Amsterdam")
    # The clocks go forward at 01:00 UTC on 29 March 2026.
    start = datetime(2026, 3, 29, 0, 30, tzinfo=UTC)
    stopped = AwaitingSummary(
        SESSION,
        READER,
        BOOK,
        start.astimezone(zone),
        stopped_at=(start + 90 * MINUTE).astimezone(zone),
        pauses=(
            Pause(
                (start + 40 * MINUTE).astimezone(zone),
                (start + 60 * MINUTE).astimezone(zone),
                FIRST,
            ),
        ),
    )

    assert timer_time(stopped) == 70 * MINUTE


@pytest.mark.requirement("SES-019")
def test_one_interval_gives_the_whole_reading_time_to_its_day() -> None:
    assert time_of_days(session(20), 12 * MINUTE) == {FIRST: 12 * MINUTE}


@pytest.mark.requirement("SES-019")
@pytest.mark.parametrize(
    ("lengths", "parts"),
    [((20, 25, 300), (20, 20, 20)), ((5, 25, 300), (5, 25, 30))],
)
def test_a_shorter_reading_time_is_taken_from_the_longest_intervals_first(
    lengths: tuple[int, ...], parts: tuple[int, ...]
) -> None:
    found = time_of_days(session(*lengths, days=(0, 1, 2)), 60 * MINUTE)

    assert found == {FIRST + place * DAY: part * MINUTE for place, part in enumerate(parts)}


@pytest.mark.requirement("SES-019")
def test_two_intervals_of_one_day_are_one_sum() -> None:
    assert time_of_days(session(10, 5, 7, days=(0, 0, 1)), 22 * MINUTE) == {
        FIRST: 15 * MINUTE,
        FIRST + DAY: 7 * MINUTE,
    }


@pytest.mark.requirement("SES-019")
@given(
    st.lists(st.integers(min_value=0, max_value=300), min_size=1, max_size=6),
    st.integers(min_value=0, max_value=1_000_000),
)
def test_the_parts_add_up_to_the_reading_time_and_none_is_longer_than_its_interval(
    lengths: list[int], thousandths: int
) -> None:
    days = tuple(range(len(lengths)))
    read = session(*lengths, days=days)
    reading_time = timer_time(read) * thousandths / 1_000_000

    found = time_of_days(read, reading_time)

    assert sum(found.values(), timedelta(0)) == reading_time
    assert all(
        found[FIRST + place * DAY] <= length * MINUTE for place, length in enumerate(lengths)
    )


@pytest.mark.requirement("STREAK-001")
def test_a_day_of_15_minutes_is_a_streak_day_and_one_second_less_is_none() -> None:
    assert not makes_streak_day(timedelta(minutes=14, seconds=59))
    assert makes_streak_day(timedelta(minutes=15))


@pytest.mark.requirement("SCORE-007")
def test_only_the_time_that_reaches_15_minutes_brings_a_day_to_a_streak_day() -> None:
    assert brings_to_streak_day(8 * MINUTE, 7 * MINUTE)
    assert not brings_to_streak_day(15 * MINUTE, 7 * MINUTE)
    assert not brings_to_streak_day(8 * MINUTE, 6 * MINUTE)


def done(*days: DayDone, told: bool = True) -> Done:
    return Done(days=days, told=told, summary=False, questions=(), answers=())


@pytest.mark.requirement("SCORE-003")
def test_each_day_has_its_own_limit() -> None:
    found = score(done(DayDone(0, 40 * MINUTE), DayDone(0, 20 * MINUTE)))

    assert found.parts == (Part("reading", 100, limited=True),)


@pytest.mark.requirement("SCORE-003")
def test_the_limit_of_one_day_leaves_the_other_alone() -> None:
    found = score(done(DayDone(30, 10 * MINUTE), DayDone(0, 10 * MINUTE)))

    assert found.parts == (Part("reading", 20, limited=True),)


@pytest.mark.requirement("SCORE-007")
def test_two_days_that_continue_a_streak_earn_ten_points_in_one_part() -> None:
    days = (
        DayDone(0, 20 * MINUTE, earns_streak=True),
        DayDone(0, 20 * MINUTE, earns_streak=True),
    )

    assert score(done(*days)).parts == (Part("reading", 80), Part("streak", 10))
    assert score(done(*days, told=False)).parts == (Part("reading", 80),)


@pytest.mark.requirement("SES-016")
def test_a_reading_session_over_two_days_counts_two_days_read() -> None:
    assert days_read([session(5, 5, days=(0, 1))]) == 2
    assert days_read([session(5), session(5)]) == 1


@pytest.mark.requirement("STAT-012")
def test_the_days_read_add_up_the_full_minutes_of_each_reading_session() -> None:
    first = session(10, 5, days=(0, 1))
    second = session(7)

    found = minutes_of_days(
        [(first, 14 * MINUTE + timedelta(seconds=59)), (second, timer_time(second))]
    )

    # 9 full minutes and 7 on the first day.
    assert found == [DayRead(FIRST, 16), DayRead(FIRST + DAY, 5)]


@pytest.mark.requirement("STAT-012")
def test_the_newest_400_days_are_kept_the_oldest_first() -> None:
    sessions = [session(1, days=(offset,)) for offset in range(401)]

    found = minutes_of_days([(each, MINUTE) for each in sessions])

    assert [each.day for each in found] == [FIRST + offset * DAY for offset in range(1, 401)]


@pytest.mark.requirement("STAT-005")
def test_a_reading_session_without_a_day_counts_on_the_date_of_its_start() -> None:
    undated = session(5, dated=False)

    assert minutes_of_days([(undated, 5 * MINUTE)]) == [DayRead(START.date(), 5)]
    assert days_read([undated]) == 1


def read(*intervals: tuple[int, int], speed: int | None = None, started: int = 0) -> SessionRead:
    """Each interval with the days after the offer and its minutes, at 17:00."""
    reads = tuple(
        IntervalRead(
            START + offset * DAY + MINUTE * 60, FIRST + offset * DAY, timedelta(minutes=length)
        )
        for offset, length in intervals
    )
    begun = START + started * DAY + timedelta(hours=1)
    return SessionRead(
        ReadingSessionId(UUID(int=10)), BOOK, begun, FIRST + started * DAY, reads, speed
    )


def accepted(kind: ChallengeKind, target: int, hour: int = 16) -> Attempt:
    at = START.replace(hour=hour)
    offer = ChallengeOffer(
        ChallengeId(UUID(int=1)),
        READER,
        kind,
        at,
        FIRST,
        target,
        None,
        BOOK if kind == "reading_speed" else None,
    )
    return Attempt(offer, (ChallengeAnswer("accepted", at, FIRST),), ())


@pytest.mark.requirement("CHAL-008")
def test_an_interval_after_the_acceptance_counts_where_the_session_started_before_it() -> None:
    begun = read((-1, 30), (1, 20), (7, 40), started=-1)

    progress = progress_of(accepted("weekly_reading_time", 100), [begun])

    assert progress == (20, FIRST + DAY)


@pytest.mark.requirement("CHAL-008")
def test_a_speed_counts_by_the_start_of_the_reading_session() -> None:
    attempt = accepted("reading_speed", 115)
    begun = read((1, 20), speed=200, started=-1)

    assert progress_of(attempt, [begun]) is None
    assert [each.speed for each in of_the_run(attempt.offer, attempt.answers, [begun])] == [None]


@pytest.mark.requirement("CHAL-006")
def test_intervals_without_full_minutes_add_up_before_the_minutes_are_cut() -> None:
    three = [(1, timedelta(minutes=5, seconds=40))] * 3
    intervals = tuple(
        IntervalRead(START + place * MINUTE + DAY, FIRST + day * DAY, time)
        for place, (day, time) in enumerate(three)
    )
    one = SessionRead(
        ReadingSessionId(UUID(int=10)), BOOK, START + DAY, FIRST + DAY, intervals, None
    )

    assert progress_of(accepted("weekly_reading_time", 100), [one]) == (17, FIRST + DAY)


@pytest.mark.requirement("CHAL-006")
def test_the_usual_week_counts_each_interval_in_its_own_week() -> None:
    both = read((-1, 100), (-8, 102), started=-8)

    found = entry_of("weekly_reading_time").numbers(SoFar(FIRST, (both,), None, frozenset(), ()))

    assert found is not None
    assert (found.target, found.usual) == (130, 101)
