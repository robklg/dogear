"""Any sequence of stops and summaries, repeated or out of order, leaves a session consistent."""

from datetime import UTC, datetime, timedelta
from itertools import pairwise
from uuid import UUID

import pytest
from hypothesis import strategies as st
from hypothesis.stateful import RuleBasedStateMachine, invariant, rule

from dogear_domain.identifiers import AccountId, BookId, ReadingSessionId, SummaryId
from dogear_domain.reading import (
    AwaitingSummary,
    Completed,
    CompletedWithoutSummary,
    GivenInterval,
    Reading,
    ReadingSession,
    complete_with_summary,
    complete_without_summary,
    intervals_of,
    record_timer,
    start_reading,
    stop_reading,
)
from dogear_domain.rejection import Rejected

START = datetime(2026, 3, 14, 16, 0, tzinfo=UTC)
ORDER = (Reading, AwaitingSummary, Completed)
# A device clock may be set back, so a moment can precede the one before it.
moments = st.timedeltas(min_value=timedelta(hours=-1), max_value=timedelta(hours=12)).map(
    lambda offset: START + offset
)
summaries = st.sampled_from(["A fox outwits a crow.", "A crow drops a cheese.", " ", ""])


class ReadingSessionMachine(RuleBasedStateMachine):
    def __init__(self) -> None:
        super().__init__()
        self.session: ReadingSession = start_reading(
            ReadingSessionId(UUID(int=1)), AccountId(UUID(int=2)), BookId(UUID(int=3)), at=START
        )
        self.states: list[type[ReadingSession]] = [Reading]

    def record(self, result: ReadingSession | Rejected[str]) -> None:
        if not isinstance(result, Rejected) and result != self.session:
            self.session = result
            self.states.append(type(result))

    @rule(at=moments)
    def stop(self, at: datetime) -> None:
        self.record(stop_reading(self.session, at=at))

    @rule(at=moments, text=summaries)
    def summarise(self, at: datetime, text: str) -> None:
        self.record(complete_with_summary(self.session, SummaryId(UUID(int=4)), text, at=at))

    @rule()
    def repeat_the_stop(self) -> None:
        session = self.session
        if isinstance(session, AwaitingSummary):
            assert stop_reading(session, at=session.stopped_at) == session

    @rule()
    def repeat_the_summary(self) -> None:
        session = self.session
        if isinstance(session, Completed):
            summary = session.summary
            repeated = complete_with_summary(
                session, SummaryId(UUID(int=9)), summary.text, at=summary.written_at
            )
            assert repeated == session

    @invariant()
    def the_states_follow_one_order(self) -> None:
        assert tuple(self.states) == ORDER[: len(self.states)]

    @invariant()
    def the_recorded_moments_never_run_backwards(self) -> None:
        session = self.session
        if isinstance(session, AwaitingSummary | Completed):
            assert session.started_at <= session.stopped_at
        if isinstance(session, Completed):
            assert session.stopped_at <= session.summary.written_at
            assert session.summary.text.strip() != ""


TestReadingSession = pytest.mark.requirement("SES-001")(ReadingSessionMachine.TestCase)


GOALS = ("vocabulary", "comprehension")


class ReadingSessionWithGoalsMachine(ReadingSessionMachine):
    def __init__(self) -> None:
        super().__init__()
        self.session: ReadingSession = start_reading(
            ReadingSessionId(UUID(int=1)),
            AccountId(UUID(int=2)),
            BookId(UUID(int=3)),
            at=START,
            goals=GOALS,
        )

    @invariant()
    def the_goals_of_the_start_stay(self) -> None:
        assert self.session.goals == GOALS


TestReadingSessionWithGoals = pytest.mark.requirement("SES-014")(
    ReadingSessionWithGoalsMachine.TestCase
)


class ReadingSessionWithPausesMachine(RuleBasedStateMachine):
    """Stops, lists of reading intervals and hand-ins in any order."""

    def __init__(self) -> None:
        super().__init__()
        self.session: ReadingSession = start_reading(
            ReadingSessionId(UUID(int=1)), AccountId(UUID(int=2)), BookId(UUID(int=3)), at=START
        )

    def record(self, result: ReadingSession | Rejected[str]) -> None:
        if isinstance(result, Rejected):
            return
        completed = Completed | CompletedWithoutSummary
        assert not isinstance(self.session, completed) or result == self.session
        self.session = result

    @rule(at=moments)
    def stop(self, at: datetime) -> None:
        self.record(stop_reading(self.session, at=at))

    @rule(
        offsets=st.lists(st.integers(min_value=0, max_value=600), min_size=1, max_size=7),
        runs=st.booleans(),
    )
    def send_the_intervals(self, offsets: list[int], *, runs: bool) -> None:
        moments_sent = [
            START + timedelta(minutes=sum(offsets[1 : i + 1])) for i in range(len(offsets))
        ]
        sent = [
            GivenInterval(
                moments_sent[i], moments_sent[i + 1] if i + 1 < len(moments_sent) else None
            )
            for i in range(0, len(moments_sent), 2)
        ]
        if runs:
            sent[-1] = GivenInterval(sent[-1].started_at, None)
        self.record(record_timer(self.session, sent))

    @rule(at=moments, text=summaries)
    def summarise(self, at: datetime, text: str) -> None:
        self.record(complete_with_summary(self.session, SummaryId(UUID(int=4)), text, at=at))

    @rule(at=moments)
    def hand_in_without_a_summary(self, at: datetime) -> None:
        self.record(complete_without_summary(self.session, at=at))

    @invariant()
    def the_intervals_are_in_order(self) -> None:
        intervals = intervals_of(self.session)
        for interval in intervals:
            assert interval.started_at <= interval.stopped_at
        for before, after in pairwise(intervals):
            assert before.stopped_at <= after.started_at

    @invariant()
    def the_first_start_stays(self) -> None:
        assert self.session.started_at == START


TestReadingSessionWithPauses = pytest.mark.requirement("SES-001")(
    ReadingSessionWithPausesMachine.TestCase
)
