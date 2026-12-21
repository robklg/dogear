from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import override
from uuid import UUID

import pytest
from hypothesis import given
from hypothesis import strategies as st

from dogear_adapters.fakes import (
    FixedClock,
    MemoryDatabase,
    ScriptedAssessor,
    SequentialIdentifiers,
)
from dogear_application.assessment import (
    ATTEMPT_TIME_LIMIT,
    FIRST_RETRY_DELAY,
    LONGEST_RETRY_DELAY,
    Assessed,
    AssessmentUseCases,
    Postponed,
    retry_delay,
)
from dogear_application.books import BookUseCases
from dogear_application.ports import AssessorRejection, Judgement, SummaryAssessor
from dogear_application.reading import ReadingSessionView, ReadingUseCases
from dogear_domain.assessment import Assessment
from dogear_domain.books import Book
from dogear_domain.identifiers import AccountId, ReadingSessionId, SummaryId
from dogear_domain.reading import Completed, SummaryText
from dogear_domain.rejection import Rejected

READER = AccountId(UUID(int=101))
SESSION = ReadingSessionId(UUID(int=201))
OTHER_SESSION = ReadingSessionId(UUID(int=202))
START = datetime(2026, 3, 14, 16, 0, tzinfo=UTC)
TEXT = "A fox outwits a crow."
OTHER_TEXT = "The crow drops the cheese."
ANSWER = Judgement(score=70, model="model-a", rubric="summary-1")
UNAVAILABLE: Rejected[AssessorRejection] = Rejected("assessor_unavailable")


@dataclass(slots=True)
class FaultyAssessor(SummaryAssessor):
    """Raises for one text, as an adapter with a defect does, and answers for every other."""

    faulty: SummaryText
    assessed: list[SummaryText] = field(default_factory=list)

    @override
    async def assess(self, text: SummaryText) -> Judgement | Rejected[AssessorRejection]:
        self.assessed.append(text)
        if text == self.faulty:
            raise RuntimeError
        return ANSWER


@dataclass(slots=True)
class WatchingAssessor(SummaryAssessor):
    """Notes what is stored about the pending assessments at the moment it is asked."""

    database: MemoryDatabase
    seen: list[tuple[datetime, int]] = field(default_factory=list)

    @override
    async def assess(self, text: SummaryText) -> Judgement | Rejected[AssessorRejection]:
        self.seen = [(due.at, due.attempts) for due in self.database.state.pending.values()]
        return ANSWER


async def summarize(
    books: BookUseCases, reading: ReadingUseCases, session: ReadingSessionId, text: str
) -> SummaryId:
    book = await books.add("The Fox and the Crow", "en", 48)
    assert isinstance(book, Book)
    _ = await reading.start(READER, session, book.id, START)
    _ = await reading.stop(READER, session, START + timedelta(minutes=20))
    view = await reading.submit_summary(READER, session, text, START + timedelta(minutes=25))
    assert isinstance(view, ReadingSessionView)
    assert isinstance(view.session, Completed)
    return view.session.summary.id


@pytest.fixture(autouse=True)
async def summary(books: BookUseCases, reading: ReadingUseCases) -> SummaryId:
    return await summarize(books, reading, SESSION, TEXT)


@pytest.fixture
def faulty(
    database: MemoryDatabase, clock: FixedClock, identifiers: SequentialIdentifiers
) -> AssessmentUseCases:
    """The use cases with an assessor that raises for the first summary."""
    return AssessmentUseCases(
        database=database,
        assessor=FaultyAssessor(faulty=SummaryText(TEXT)),
        identifiers=identifiers,
        clock=clock,
    )


async def stored_assessment(
    reading: ReadingUseCases, session: ReadingSessionId = SESSION
) -> Assessment | None:
    view = await reading.get(READER, session)
    assert isinstance(view, ReadingSessionView)
    return view.assessment


@pytest.mark.requirement("ASM-001")
async def test_the_answer_of_the_worker_becomes_the_assessment_of_the_summary(
    assessment: AssessmentUseCases,
    reading: ReadingUseCases,
    assessor: ScriptedAssessor,
    summary: SummaryId,
) -> None:
    assessor.answers.append(ANSWER)

    outcome = await assessment.assess_next()

    stored = await stored_assessment(reading)
    assert outcome == Assessed(summary)
    assert assessor.assessed == [TEXT]
    assert stored is not None
    assert (stored.score, stored.origin.model, stored.origin.rubric) == (70, "model-a", "summary-1")


async def test_nothing_is_pending_after_an_assessment(
    assessment: AssessmentUseCases, assessor: ScriptedAssessor, database: MemoryDatabase
) -> None:
    assessor.answers.append(ANSWER)

    _ = await assessment.assess_next()

    assert database.pending_summaries() == []
    assert await assessment.assess_next() is None


@pytest.mark.requirement("ASM-003")
@pytest.mark.parametrize(
    "failure",
    [
        (UNAVAILABLE, "assessor_unavailable"),
        (
            Judgement(score=101, model="model-a", rubric="summary-1"),
            "assessment_score_out_of_range",
        ),
        (Judgement(score=70, model="", rubric="summary-1"), "assessment_model_missing"),
    ],
)
async def test_a_failed_assessment_stays_pending_and_waits(
    assessment: AssessmentUseCases,
    reading: ReadingUseCases,
    assessor: ScriptedAssessor,
    clock: FixedClock,
    failure: tuple[Judgement | Rejected[AssessorRejection], str],
) -> None:
    answer, code = failure
    assessor.answers.extend([answer, ANSWER])

    first = await assessment.assess_next()
    too_early = await assessment.assess_next()
    clock.advance(retry_delay(0))
    later = await assessment.assess_next()

    assert isinstance(first, Postponed)
    assert (first.code, first.attempts) == (code, 1)
    assert too_early is None
    assert isinstance(later, Assessed)
    assert await stored_assessment(reading) is not None


@pytest.mark.requirement("ASM-003")
async def test_a_postponed_assessment_tells_how_often_it_was_tried(
    assessment: AssessmentUseCases, assessor: ScriptedAssessor, clock: FixedClock
) -> None:
    assessor.answers.extend([UNAVAILABLE, UNAVAILABLE])

    first = await assessment.assess_next()
    clock.advance(retry_delay(0))
    second = await assessment.assess_next()

    assert isinstance(first, Postponed)
    assert isinstance(second, Postponed)
    assert (first.attempts, second.attempts) == (1, 2)


@pytest.mark.requirement("ASM-008")
async def test_a_summary_whose_assessment_raises_holds_up_no_other(
    faulty: AssessmentUseCases,
    database: MemoryDatabase,
    books: BookUseCases,
    reading: ReadingUseCases,
    summary: SummaryId,
) -> None:
    other = await summarize(books, reading, OTHER_SESSION, OTHER_TEXT)

    with pytest.raises(RuntimeError):
        _ = await faulty.assess_next()
    after_the_fault = await faulty.assess_next()
    nothing_due = await faulty.assess_next()

    assert after_the_fault == Assessed(other)
    assert nothing_due is None
    assert database.pending_summaries() == [summary]
    assert await stored_assessment(reading, OTHER_SESSION) is not None


@pytest.mark.requirement("ASM-008")
async def test_an_attempt_that_raised_is_tried_again_after_the_wait(
    faulty: AssessmentUseCases,
    assessment: AssessmentUseCases,
    clock: FixedClock,
    reading: ReadingUseCases,
) -> None:
    with pytest.raises(RuntimeError):
        _ = await faulty.assess_next()
    too_early = await assessment.assess_next()
    clock.advance(retry_delay(0))
    later = await assessment.assess_next()

    assert too_early is None
    assert isinstance(later, Assessed)
    assert await stored_assessment(reading) is not None


@pytest.mark.requirement("ASM-008")
async def test_the_attempt_is_counted_and_the_wait_is_set_before_the_worker_is_asked(
    database: MemoryDatabase, clock: FixedClock, identifiers: SequentialIdentifiers
) -> None:
    assessor = WatchingAssessor(database)
    assessment = AssessmentUseCases(
        database=database, assessor=assessor, identifiers=identifiers, clock=clock
    )

    _ = await assessment.assess_next()

    assert assessor.seen == [(clock.now() + retry_delay(0), 1)]


@pytest.mark.requirement("ASM-008")
def test_every_wait_is_longer_than_an_attempt_may_take() -> None:
    assert all(retry_delay(attempts) > ATTEMPT_TIME_LIMIT for attempts in range(20))


@pytest.mark.requirement("ASM-003")
async def test_the_wait_grows_with_every_failure_up_to_a_limit() -> None:
    delays = [retry_delay(attempts) for attempts in range(20)]

    assert delays == sorted(delays)
    assert delays[0] < delays[1] < delays[2]
    assert delays[-1] == LONGEST_RETRY_DELAY


@pytest.mark.requirement("ASM-010")
def test_an_assessment_keeps_failing_once_its_wait_is_the_longest_one(summary: SummaryId) -> None:
    keeps_failing = [
        Postponed(summary, "assessor_unavailable", attempts).keeps_failing
        for attempts in range(1, 9)
    ]

    assert keeps_failing == [False, False, False, False, False, True, True, True]
    assert retry_delay(4) < LONGEST_RETRY_DELAY == retry_delay(5)


@pytest.mark.requirement("ASM-003")
@given(attempts=st.integers(min_value=0, max_value=100_000))
def test_the_wait_doubles_from_the_first_delay_up_to_the_longest_one(attempts: int) -> None:
    doubled = FIRST_RETRY_DELAY * (1 << min(attempts, 20))

    assert retry_delay(attempts) == min(doubled, LONGEST_RETRY_DELAY)
