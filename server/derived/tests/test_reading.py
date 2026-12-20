from datetime import UTC, datetime, timedelta, timezone, tzinfo
from uuid import UUID
from zoneinfo import ZoneInfo

import pytest
from hypothesis import example, given
from hypothesis import strategies as st

from dogear_derived.reading import reading_time
from dogear_domain.identifiers import AccountId, BookId, ReadingSessionId, SummaryId
from dogear_domain.reading import AwaitingSummary, Completed, Summary, SummaryText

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

    assert reading_time(session) == 20 * MINUTE


@pytest.mark.requirement("SES-005")
def test_writing_the_summary_adds_no_reading_time() -> None:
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

    assert reading_time(completed) == reading_time(awaiting)


@pytest.mark.requirement("SES-005")
@given(started_at=starts, read=reading_times, start_zone=zones, stop_zone=zones)
@example(
    started_at=BEFORE_THE_CLOCKS_GO_FORWARD, read=HOUR, start_zone=AMSTERDAM, stop_zone=AMSTERDAM
)
def test_reading_time_is_the_same_in_whatever_zone_a_moment_is_reported(
    started_at: datetime, read: timedelta, start_zone: tzinfo, stop_zone: tzinfo
) -> None:
    session = stopped(started_at.astimezone(start_zone), (started_at + read).astimezone(stop_zone))

    assert reading_time(session) == read


@pytest.mark.requirement("SES-005")
@given(started_at=starts, read=reading_times)
def test_reading_time_is_never_negative(started_at: datetime, read: timedelta) -> None:
    assert reading_time(stopped(started_at, started_at + read)) >= timedelta(0)


@pytest.mark.requirement("SES-005")
def test_a_stop_before_the_start_is_a_fault() -> None:
    session = stopped(START, START - MINUTE)

    with pytest.raises(ValueError, match="stopped before it started"):
        _ = reading_time(session)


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
        _ = reading_time(stopped(started_at, stopped_at))
