"""The background work that has story notes written."""

import asyncio
import logging
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from typing import override
from uuid import UUID

import pytest

from dogear_adapters.fakes import (
    FixedClock,
    MemoryDatabase,
    ScriptedPageReader,
    ScriptedStoryNoteWriter,
)
from dogear_api.background import run_background_work, write_pending_story_notes
from dogear_api.composition import Wiring
from dogear_application.ports import (
    AssessmentRequest,
    Assessor,
    AssessorRejection,
    Judgement,
    ReadPages,
    StoryNoteWriter,
    StoryRequest,
    StoryWriterRejection,
    WrittenNotes,
)
from dogear_application.retries import LONGEST_RETRY_DELAY
from dogear_domain.accounts import Account
from dogear_domain.books import Book
from dogear_domain.identifiers import AccountId, ReadingSessionId, ScanId
from dogear_domain.reading import ReadPage, Scan
from dogear_domain.rejection import Rejected
from dogear_logs.lines import line_of

START = datetime(2026, 3, 14, 16, 0, tzinfo=UTC)
SESSION = ReadingSessionId(UUID(int=201))
TEXT = "A fox outwits a crow."
LOGGER = "dogear_api.background"


class EndOfTestError(Exception):
    """Ends the background work from its pause."""


async def stop_at_once(_seconds: float) -> None:
    raise EndOfTestError


@dataclass(slots=True)
class LongPauses:
    """A pause during which every wait passes."""

    clock: FixedClock
    limit: int
    taken: int = 0

    async def pause(self, _seconds: float) -> None:
        self.taken += 1
        if self.taken == self.limit:
            raise EndOfTestError
        self.clock.advance(LONGEST_RETRY_DELAY)


class FaultyWriter(StoryNoteWriter):
    @override
    async def write(self, request: StoryRequest) -> WrittenNotes | Rejected[StoryWriterRejection]:
        raise RuntimeError


async def until(holds: Callable[[], bool]) -> None:
    """Give the background work time, up to five seconds, until something holds."""
    for _attempt in range(5000):
        if holds():
            return
        await asyncio.sleep(0.001)
    raise AssertionError("the background work did not get there")


class NeverAnswers(Assessor):
    @override
    async def assess(self, request: AssessmentRequest) -> Judgement | Rejected[AssessorRejection]:
        _ = await asyncio.Event().wait()
        return Rejected("assessor_unavailable")


@pytest.fixture
def clock(wiring: Wiring) -> FixedClock:
    assert isinstance(wiring.clock, FixedClock)
    return wiring.clock


async def photographed(
    wiring: Wiring, clock: FixedClock, page_reader: ScriptedPageReader
) -> AccountId:
    """A reading session with one page, whose notes are due."""
    account = await wiring.accounts.create("Bookworm", "reader", "open sesame")
    assert isinstance(account, Account)
    book = await wiring.books.add(account.id, "The Fox and the Crow", "en", None)
    assert isinstance(book, Book)
    _ = await wiring.reading.start(account.id, SESSION, book.id, START)
    _ = await wiring.reading.stop(account.id, SESSION, START + timedelta(minutes=20))
    page = ReadPage(number=1, text=TEXT, framing="whole", legibility="clear")
    page_reader.answer = ReadPages(pages=[page], model="a-model")
    scan = await wiring.reading.scan(
        account.id, SESSION, ScanId(UUID(int=301)), b"\xff\xd8\xff page", START
    )
    assert isinstance(scan, Scan)
    clock.advance(timedelta(seconds=5))
    return account.id


@pytest.mark.requirement("FOLLOW-001")
async def test_pending_story_notes_are_written_in_the_background(
    wiring: Wiring, clock: FixedClock, page_reader: ScriptedPageReader
) -> None:
    _ = await photographed(wiring, clock, page_reader)

    with pytest.raises(EndOfTestError):
        await write_pending_story_notes(wiring.story_notes, pause=stop_at_once)

    database = wiring.database
    assert isinstance(database, MemoryDatabase)
    assert list(database.state.story_notes) == [SESSION]


@pytest.mark.requirement("FOLLOW-006")
async def test_notes_that_keep_failing_are_logged_at_level_error(
    wiring: Wiring,
    clock: FixedClock,
    page_reader: ScriptedPageReader,
    caplog: pytest.LogCaptureFixture,
) -> None:
    _ = await photographed(wiring, clock, page_reader)
    down = ScriptedStoryNoteWriter(answers=[Rejected("story_note_writer_unavailable")] * 7)
    failing = replace(wiring, story_note_writer=down)

    with pytest.raises(EndOfTestError):
        await write_pending_story_notes(failing.story_notes, 1.0, LongPauses(clock, 7).pause)

    lines = [line_of(record) for record in caplog.records if record.name == LOGGER]
    assert [line["attempts"] for line in lines] == [1, 2, 3, 4, 5, 6, 7]
    assert [line["level"] for line in lines] == [*["warning"] * 5, "error", "error"]
    assert {line["event"] for line in lines} == {"story_notes_postponed"}


@pytest.mark.requirement("ASM-009")
async def test_a_fault_is_logged_and_assessments_go_on(
    wiring: Wiring,
    clock: FixedClock,
    page_reader: ScriptedPageReader,
    caplog: pytest.LogCaptureFixture,
) -> None:
    reader = await photographed(wiring, clock, page_reader)
    _ = await wiring.reading.submit_summary(reader, SESSION, TEXT, START + timedelta(hours=1))
    _ = await wiring.reading.pages_complete(reader, SESSION, "en")
    faulty = replace(wiring, story_note_writer=FaultyWriter())

    task = asyncio.create_task(
        run_background_work(faulty.assessment, faulty.story_notes, faulty.kept, idle_seconds=0.001)
    )
    database = wiring.database
    assert isinstance(database, MemoryDatabase)
    await until(
        lambda: (
            not database.pending_assessments()
            and any(record.levelno == logging.ERROR for record in caplog.records)
        )
    )

    assert not task.done()
    _ = task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task


@pytest.mark.requirement("FOLLOW-006")
async def test_a_slow_assessment_holds_up_no_story_notes(
    wiring: Wiring, clock: FixedClock, page_reader: ScriptedPageReader
) -> None:
    reader = await photographed(wiring, clock, page_reader)
    _ = await wiring.reading.submit_summary(reader, SESSION, TEXT, START + timedelta(hours=1))
    _ = await wiring.reading.pages_complete(reader, SESSION, "en")
    database = wiring.database
    assert isinstance(database, MemoryDatabase)

    slow = replace(wiring, assessor=NeverAnswers())
    task = asyncio.create_task(
        run_background_work(slow.assessment, slow.story_notes, slow.kept, idle_seconds=0.001)
    )
    await until(lambda: SESSION in database.state.story_notes)

    _ = task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
