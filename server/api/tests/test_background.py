import asyncio
import logging
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from typing import override
from uuid import UUID

import pytest

from dogear_adapters.fakes import FixedClock, ScriptedAssessor
from dogear_api.background import LONGEST_FAULT_WAIT_SECONDS, assess_pending_summaries
from dogear_api.composition import Wiring
from dogear_application.assessment import LONGEST_RETRY_DELAY
from dogear_application.ports import (
    AssessorRejection,
    Database,
    Judgement,
    SummaryAssessor,
    UnitOfWork,
)
from dogear_application.reading import ReadingSessionView
from dogear_domain.accounts import Account
from dogear_domain.assessment import Assessment
from dogear_domain.books import Book
from dogear_domain.identifiers import AccountId, ReadingSessionId
from dogear_domain.reading import Completed, SummaryText
from dogear_domain.rejection import Rejected
from dogear_logs.lines import JsonLines, line_of

START = datetime(2026, 3, 14, 16, 0, tzinfo=UTC)
SESSION = ReadingSessionId(UUID(int=201))
OTHER_SESSION = ReadingSessionId(UUID(int=202))
TEXT = "A fox outwits a crow."
OTHER_TEXT = "The crow drops the cheese."
IDLE_SECONDS = 2.0
LOGGER = "dogear_api.background"


class EndOfTestError(Exception):
    """Ends the background work from its pause."""


@dataclass(slots=True)
class Pauses:
    """Takes the place of the sleep: notes each pause and ends the work after a number of them."""

    limit: int
    seconds: list[float] = field(default_factory=list)

    async def pause(self, seconds: float) -> None:
        self.seconds.append(seconds)
        if len(self.seconds) == self.limit:
            raise EndOfTestError


@dataclass(slots=True)
class LongPauses:
    """A pause during which the wait of every pending assessment passes."""

    clock: FixedClock
    limit: int
    taken: int = 0

    async def pause(self, _seconds: float) -> None:
        self.taken += 1
        if self.taken == self.limit:
            raise EndOfTestError
        self.clock.advance(LONGEST_RETRY_DELAY)


@dataclass(slots=True)
class FaultyAssessor(SummaryAssessor):
    """Raises for one text, as an adapter with a defect does, and answers for every other."""

    faulty: str

    @override
    async def assess(self, text: SummaryText) -> Judgement | Rejected[AssessorRejection]:
        if text == self.faulty:
            raise RuntimeError
        return Judgement(score=70, model="model-a", rubric="summary-1")


class UnreachableDatabase(Database):
    @override
    def begin(self) -> AbstractAsyncContextManager[UnitOfWork]:
        raise ConnectionError

    @override
    async def reachable(self) -> bool:
        return False


@pytest.fixture
async def reader(wiring: Wiring) -> AccountId:
    account = await wiring.accounts.create("Bookworm", "reader", "open sesame")
    assert isinstance(account, Account)
    return account.id


async def summarize(wiring: Wiring, reader: AccountId, session: ReadingSessionId, text: str) -> str:
    """Store a summary and return its identifier as text."""
    book = await wiring.books.add("The Fox and the Crow", "en", None)
    assert isinstance(book, Book)
    _ = await wiring.reading.start(reader, session, book.id, START)
    _ = await wiring.reading.stop(reader, session, START + timedelta(minutes=20))
    view = await wiring.reading.submit_summary(reader, session, text, START + timedelta(minutes=25))
    assert isinstance(view, ReadingSessionView)
    assert isinstance(view.session, Completed)
    return str(view.session.summary.id)


async def assessment_of(
    wiring: Wiring, reader: AccountId, session: ReadingSessionId
) -> Assessment | None:
    view = await wiring.reading.get(reader, session)
    assert isinstance(view, ReadingSessionView)
    return view.assessment


async def work_until_idle(wiring: Wiring) -> None:
    """Run the background work until nothing is due."""
    with pytest.raises(EndOfTestError):
        await assess_pending_summaries(wiring.assessment, IDLE_SECONDS, Pauses(limit=1).pause)


@pytest.mark.requirement("ASM-002")
async def test_a_pending_summary_is_assessed_in_the_background(
    wiring: Wiring, reader: AccountId
) -> None:
    _ = await summarize(wiring, reader, SESSION, TEXT)

    task = asyncio.create_task(assess_pending_summaries(wiring.assessment, idle_seconds=0.001))
    assessment = await assessment_of(wiring, reader, SESSION)
    for _attempt in range(1000):
        if assessment is not None:
            break
        await asyncio.sleep(0.001)
        assessment = await assessment_of(wiring, reader, SESSION)
    _ = task.cancel()

    assert assessment is not None


@pytest.mark.requirement("ASM-009")
async def test_a_fault_in_background_work_is_logged_and_the_work_goes_on(
    wiring: Wiring, reader: AccountId, caplog: pytest.LogCaptureFixture
) -> None:
    _ = await summarize(wiring, reader, SESSION, TEXT)
    _ = await summarize(wiring, reader, OTHER_SESSION, OTHER_TEXT)
    faulty = replace(wiring, assessor=FaultyAssessor(faulty=TEXT))
    pauses = Pauses(limit=2)

    with pytest.raises(EndOfTestError):
        await assess_pending_summaries(faulty.assessment, IDLE_SECONDS, pauses.pause)

    (error,) = [record for record in caplog.records if record.levelno == logging.ERROR]
    assert line_of(error)["event"] == "background_work_failed"
    assert '"class": "RuntimeError"' in JsonLines().format(error)
    assert await assessment_of(wiring, reader, SESSION) is None
    assert await assessment_of(wiring, reader, OTHER_SESSION) is not None


@pytest.mark.requirement("ASM-009")
async def test_the_wait_grows_while_faults_repeat_up_to_a_limit(
    wiring: Wiring, caplog: pytest.LogCaptureFixture
) -> None:
    unreachable = replace(wiring, database=UnreachableDatabase())
    pauses = Pauses(limit=12)

    with pytest.raises(EndOfTestError):
        await assess_pending_summaries(unreachable.assessment, IDLE_SECONDS, pauses.pause)

    assert pauses.seconds[:4] == [4.0, 8.0, 16.0, 32.0]
    assert pauses.seconds == sorted(pauses.seconds)
    assert pauses.seconds[-1] == LONGEST_FAULT_WAIT_SECONDS
    assert len([record for record in caplog.records if record.levelno == logging.ERROR]) == 12


@pytest.mark.requirement("ASM-009")
async def test_the_wait_is_short_again_after_work_without_a_fault(
    wiring: Wiring, reader: AccountId
) -> None:
    _ = await summarize(wiring, reader, SESSION, TEXT)
    faulty = replace(wiring, assessor=FaultyAssessor(faulty=TEXT))
    pauses = Pauses(limit=3)

    with pytest.raises(EndOfTestError):
        await assess_pending_summaries(faulty.assessment, IDLE_SECONDS, pauses.pause)

    assert pauses.seconds == [4.0, IDLE_SECONDS, IDLE_SECONDS]


async def test_a_postponed_assessment_is_logged_with_its_code_and_its_attempts(
    wiring: Wiring, reader: AccountId, caplog: pytest.LogCaptureFixture
) -> None:
    summary = await summarize(wiring, reader, SESSION, TEXT)
    unavailable: Rejected[AssessorRejection] = Rejected("assessor_unavailable")
    down = replace(wiring, assessor=ScriptedAssessor(answers=[unavailable]))

    with caplog.at_level(logging.WARNING):
        await work_until_idle(down)

    (record,) = [record for record in caplog.records if record.name == LOGGER]
    line = line_of(record)
    assert line["event"] == "assessment_postponed"
    assert line["level"] == "warning"
    assert line["code"] == "assessor_unavailable"
    assert str(line["summary"]) == summary
    assert line["attempts"] == 1
    assert TEXT not in JsonLines().format(record)


async def postponed_lines(
    wiring: Wiring, caplog: pytest.LogCaptureFixture, attempts: int
) -> list[dict[str, object]]:
    """The lines of a number of attempts in a row that the worker does not answer."""
    unavailable: Rejected[AssessorRejection] = Rejected("assessor_unavailable")
    clock = FixedClock(START + timedelta(hours=1))
    down = replace(wiring, assessor=ScriptedAssessor(answers=[unavailable] * attempts), clock=clock)

    with pytest.raises(EndOfTestError):
        await assess_pending_summaries(
            down.assessment, IDLE_SECONDS, LongPauses(clock, limit=attempts).pause
        )

    return [line_of(record) for record in caplog.records if record.name == LOGGER]


@pytest.mark.requirement("ASM-010")
async def test_an_assessment_that_keeps_failing_is_logged_at_level_error(
    wiring: Wiring, reader: AccountId, caplog: pytest.LogCaptureFixture
) -> None:
    _ = await summarize(wiring, reader, SESSION, TEXT)

    lines = await postponed_lines(wiring, caplog, attempts=7)

    assert [line["attempts"] for line in lines] == [1, 2, 3, 4, 5, 6, 7]
    assert [line["level"] for line in lines] == [*["warning"] * 5, "error", "error"]
    assert {line["event"] for line in lines} == {"assessment_postponed"}


@pytest.mark.requirement("LOG-002")
async def test_the_lines_of_each_attempt_hold_an_id_of_its_own(
    wiring: Wiring, reader: AccountId, caplog: pytest.LogCaptureFixture
) -> None:
    _ = await summarize(wiring, reader, SESSION, TEXT)

    first, second = await postponed_lines(wiring, caplog, attempts=2)

    assert isinstance(first["request_id"], UUID)
    assert isinstance(second["request_id"], UUID)
    assert first["request_id"] != second["request_id"]


@pytest.mark.requirement("LOG-002")
async def test_the_line_of_a_fault_in_background_work_holds_the_id_of_the_attempt(
    wiring: Wiring, reader: AccountId, caplog: pytest.LogCaptureFixture
) -> None:
    _ = await summarize(wiring, reader, SESSION, TEXT)
    faulty = replace(wiring, assessor=FaultyAssessor(faulty=TEXT))

    with pytest.raises(EndOfTestError):
        await assess_pending_summaries(faulty.assessment, IDLE_SECONDS, Pauses(limit=1).pause)

    (error,) = [record for record in caplog.records if record.levelno == logging.ERROR]
    assert isinstance(line_of(error)["request_id"], UUID)


async def test_work_without_a_fault_writes_no_line_at_level_error(
    wiring: Wiring, reader: AccountId, caplog: pytest.LogCaptureFixture
) -> None:
    _ = await summarize(wiring, reader, SESSION, TEXT)

    await work_until_idle(wiring)

    assert [record for record in caplog.records if record.levelno >= logging.WARNING] == []
    assert await assessment_of(wiring, reader, SESSION) is not None
