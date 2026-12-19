from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest

from dogear_adapters.fakes import FixedClock, MemoryDatabase, ScriptedAssessor
from dogear_application.assessment import (
    LONGEST_RETRY_DELAY,
    AssessmentUseCases,
    retry_delay,
)
from dogear_application.books import BookUseCases
from dogear_application.ports import AssessorRejection, Judgement
from dogear_application.reading import ReadingSessionView, ReadingUseCases
from dogear_domain.assessment import Assessment
from dogear_domain.books import Book
from dogear_domain.identifiers import AccountId, ReadingSessionId
from dogear_domain.rejection import Rejected

READER = AccountId(UUID(int=101))
SESSION = ReadingSessionId(UUID(int=201))
START = datetime(2026, 3, 14, 16, 0, tzinfo=UTC)
TEXT = "A fox outwits a crow."
UNAVAILABLE: Rejected[AssessorRejection] = Rejected("assessor_unavailable")


@pytest.fixture(autouse=True)
async def summary(books: BookUseCases, reading: ReadingUseCases) -> None:
    book = await books.add("The Fox and the Crow", "en", 48)
    assert isinstance(book, Book)
    _ = await reading.start(READER, SESSION, book.id, START)
    _ = await reading.stop(READER, SESSION, START + timedelta(minutes=20))
    _ = await reading.submit_summary(READER, SESSION, TEXT, START + timedelta(minutes=25))


async def stored_assessment(reading: ReadingUseCases) -> Assessment | None:
    view = await reading.get(READER, SESSION)
    assert isinstance(view, ReadingSessionView)
    return view.assessment


@pytest.mark.requirement("ASM-001")
async def test_the_answer_of_the_worker_becomes_the_assessment_of_the_summary(
    assessment: AssessmentUseCases, reading: ReadingUseCases, assessor: ScriptedAssessor
) -> None:
    assessor.answers.append(Judgement(score=70, model="model-a", rubric="summary-1"))

    handled = await assessment.assess_next()

    stored = await stored_assessment(reading)
    assert handled
    assert assessor.assessed == [TEXT]
    assert stored is not None
    assert (stored.score, stored.origin.model, stored.origin.rubric) == (70, "model-a", "summary-1")


async def test_nothing_is_pending_after_an_assessment(
    assessment: AssessmentUseCases, assessor: ScriptedAssessor, database: MemoryDatabase
) -> None:
    assessor.answers.append(Judgement(score=70, model="model-a", rubric="summary-1"))

    _ = await assessment.assess_next()

    assert database.pending_summaries() == []
    assert not await assessment.assess_next()


@pytest.mark.requirement("ASM-003")
@pytest.mark.parametrize(
    "answer",
    [
        UNAVAILABLE,
        Judgement(score=101, model="model-a", rubric="summary-1"),
        Judgement(score=70, model="", rubric="summary-1"),
    ],
)
async def test_a_failed_assessment_stays_pending_and_waits(
    assessment: AssessmentUseCases,
    reading: ReadingUseCases,
    assessor: ScriptedAssessor,
    clock: FixedClock,
    answer: Judgement | Rejected[AssessorRejection],
) -> None:
    assessor.answers.extend([answer, Judgement(score=70, model="model-a", rubric="summary-1")])

    first = await assessment.assess_next()
    too_early = await assessment.assess_next()
    clock.advance(retry_delay(0))
    later = await assessment.assess_next()

    assert (first, too_early, later) == (True, False, True)
    assert await stored_assessment(reading) is not None


@pytest.mark.requirement("ASM-003")
async def test_the_wait_grows_with_every_failure_up_to_a_limit() -> None:
    delays = [retry_delay(attempts) for attempts in range(20)]

    assert delays == sorted(delays)
    assert delays[0] < delays[1] < delays[2]
    assert delays[-1] == LONGEST_RETRY_DELAY
