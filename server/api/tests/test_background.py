import asyncio
import logging
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from typing import override
from uuid import UUID

import pytest

from dogear_adapters.fakes import (
    FixedClock,
    MemoryDatabase,
    ScriptedAssessor,
    ScriptedPageReader,
    scripted_judgement,
)
from dogear_adapters.fixed_dictionary import FixedDictionary
from dogear_api.background import (
    LONGEST_FAULT_WAIT_SECONDS,
    assess_pending,
    forget_kept,
    run_background_work,
)
from dogear_api.composition import Wiring
from dogear_application.kept import KeptUseCases, RetentionPeriod
from dogear_application.ports import (
    AssessmentRequest,
    Assessor,
    AssessorRejection,
    Database,
    Judgement,
    KeptPhoto,
    ReadPages,
    UnitOfWork,
)
from dogear_application.reading import ReadingSessionView
from dogear_application.retries import LONGEST_RETRY_DELAY
from dogear_domain.accounts import Account
from dogear_domain.books import Book
from dogear_domain.identifiers import AccountId, ReadingSessionId, ScanId
from dogear_domain.language import Language
from dogear_domain.photo import Photo
from dogear_domain.reading import ReadPage, Scan
from dogear_domain.rejection import Rejected
from dogear_logs.lines import JsonLines, line_of

START = datetime(2026, 3, 14, 16, 0, tzinfo=UTC)
SESSION = ReadingSessionId(UUID(int=201))
OTHER_SESSION = ReadingSessionId(UUID(int=202))
TEXT = "A fox outwits a crow."
OTHER_TEXT = "The crow drops the cheese."
PAGE = "The fox saw a crow with a piece of cheese."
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
class FaultyAssessor(Assessor):
    """Raises for one summary, as an adapter with a defect does, and answers for every other."""

    faulty: str

    @override
    async def assess(self, request: AssessmentRequest) -> Judgement | Rejected[AssessorRejection]:
        if request.summary == self.faulty:
            raise RuntimeError
        return scripted_judgement(request)


class UnreachableDatabase(Database):
    @override
    def begin(self) -> AbstractAsyncContextManager[UnitOfWork]:
        raise ConnectionError

    @override
    async def reachable(self) -> bool:
        return False


@dataclass(slots=True)
class FaultyOnce(Database):
    """A database that fails the first unit of work."""

    database: Database
    failed: bool = False

    @override
    def begin(self) -> AbstractAsyncContextManager[UnitOfWork]:
        if not self.failed:
            self.failed = True
            raise ConnectionError
        return self.database.begin()

    @override
    async def reachable(self) -> bool:
        return True


async def keep_a_photo(wiring: Wiring, session: ReadingSessionId, at: datetime) -> None:
    async with wiring.database.begin() as work:
        await work.kept.add_photo(
            KeptPhoto(ScanId(session), session, Photo(b"\xff\xd8\xff", "image/jpeg"), at)
        )


async def kept_sessions(wiring: Wiring) -> list[ReadingSessionId]:
    async with wiring.database.begin() as work:
        return list(await work.kept.sessions())


@pytest.mark.requirement("PRIV-007")
async def test_the_first_deletion_comes_at_the_start_and_the_next_after_an_hour(
    wiring: Wiring, caplog: pytest.LogCaptureFixture
) -> None:
    now = wiring.clock.now()
    await keep_a_photo(wiring, SESSION, now - timedelta(days=8))
    await keep_a_photo(wiring, OTHER_SESSION, now - timedelta(days=6))
    kept = KeptUseCases(wiring.database, wiring.clock, RetentionPeriod(7))
    seen: list[list[ReadingSessionId]] = []
    seconds: list[float] = []

    async def pause(wait: float) -> None:
        seen.append(await kept_sessions(wiring))
        seconds.append(wait)
        if len(seconds) == 2:
            raise EndOfTestError

    with caplog.at_level(logging.INFO), pytest.raises(EndOfTestError):
        await forget_kept(kept, pause=pause)

    assert seconds == [3600.0, 3600.0]
    assert seen == [[OTHER_SESSION], [OTHER_SESSION]]
    (line,) = [line_of(record) for record in caplog.records if record.name == LOGGER]
    assert (line["event"], line["level"]) == ("kept_records_deleted", "info")
    assert (line["photos"], line["answers"]) == (1, 0)


async def look_up_words(wiring: Wiring, *words: str) -> None:
    async with wiring.database.begin() as work:
        answers = dict.fromkeys(words)
        await work.dictionary_entries.store("fixed", Language("en"), answers, wiring.clock.now())


async def looked_up(wiring: Wiring, *words: str) -> list[str]:
    async with wiring.database.begin() as work:
        found = await work.dictionary_entries.of(
            "fixed", Language("en"), words, datetime.min.replace(tzinfo=UTC)
        )
        return sorted(found)


@pytest.mark.requirement("PRIV-011")
async def test_an_answer_of_the_dictionary_goes_after_its_time(wiring: Wiring) -> None:
    clock = wiring.clock
    assert isinstance(clock, FixedClock)
    informed = replace(wiring, dictionary=FixedDictionary())
    await look_up_words(informed, "owl")
    clock.advance(timedelta(days=89))
    await look_up_words(informed, "fox")
    seen: list[list[str]] = []

    async def pause(_wait: float) -> None:
        seen.append(await looked_up(informed, "owl", "fox"))
        if len(seen) == 2:
            raise EndOfTestError
        clock.advance(timedelta(days=1, seconds=1))

    with pytest.raises(EndOfTestError):
        await forget_kept(informed.kept, pause=pause)

    assert seen == [["fox", "owl"], ["fox"]]


@pytest.mark.requirement("PRIV-011")
async def test_without_a_dictionary_every_answer_of_one_goes_at_the_start(wiring: Wiring) -> None:
    await look_up_words(wiring, "owl")

    with pytest.raises(EndOfTestError):
        await forget_kept(wiring.kept, pause=Pauses(limit=1).pause)

    assert await looked_up(wiring, "owl") == []


@pytest.mark.requirement("PRIV-007", "ASM-009")
async def test_a_fault_of_a_deletion_is_logged_and_the_deletion_goes_on(
    wiring: Wiring, caplog: pytest.LogCaptureFixture
) -> None:
    await keep_a_photo(wiring, SESSION, wiring.clock.now())
    kept = KeptUseCases(FaultyOnce(wiring.database), wiring.clock, retention=None)
    pauses = Pauses(limit=2)

    with pytest.raises(EndOfTestError):
        await forget_kept(kept, pause=pauses.pause)

    assert pauses.seconds == [LONGEST_FAULT_WAIT_SECONDS, 3600.0]
    (error,) = [record for record in caplog.records if record.levelno == logging.ERROR]
    assert line_of(error)["event"] == "background_work_failed"
    assert await kept_sessions(wiring) == []


@pytest.mark.requirement("ASM-009")
async def test_a_fault_of_a_deletion_stops_no_other_work(wiring: Wiring, reader: AccountId) -> None:
    await summarize(wiring, reader, SESSION, TEXT)
    clock = wiring.clock
    assert isinstance(clock, FixedClock)
    # The story notes of the photo are due some seconds after it.
    clock.advance(timedelta(minutes=1))
    kept = KeptUseCases(UnreachableDatabase(), wiring.clock, retention=None)

    task = asyncio.create_task(
        run_background_work(wiring.assessment, wiring.story_notes, kept, idle_seconds=0.001)
    )
    database = wiring.database
    assert isinstance(database, MemoryDatabase)
    for _attempt in range(1000):
        if await is_assessed(wiring, reader, SESSION) and SESSION in database.state.story_notes:
            break
        await asyncio.sleep(0.001)

    assert await is_assessed(wiring, reader, SESSION)
    assert SESSION in database.state.story_notes
    assert not task.done()
    _ = task.cancel()


@pytest.fixture
async def reader(wiring: Wiring) -> AccountId:
    account = await wiring.accounts.create("Bookworm", "reader", "open sesame")
    assert isinstance(account, Account)
    return account.id


async def summarize(
    wiring: Wiring, reader: AccountId, session: ReadingSessionId, text: str
) -> None:
    """Hand in a reading session with a photographed page, its assessment due at once."""
    book = await wiring.books.add(reader, "The Fox and the Crow", "en", None)
    assert isinstance(book, Book)
    _ = await wiring.reading.start(reader, session, book.id, START)
    _ = await wiring.reading.stop(reader, session, START + timedelta(minutes=20))
    page_reader = wiring.page_reader
    assert isinstance(page_reader, ScriptedPageReader)
    page = ReadPage(number=1, text=PAGE, framing="whole", legibility="clear")
    page_reader.answer = ReadPages(pages=[page], model="a-model")
    scan_id = ScanId(UUID(int=session.int + 100))
    scan = await wiring.reading.scan(reader, session, scan_id, b"\xff\xd8\xff page", START)
    assert isinstance(scan, Scan)
    _ = await wiring.reading.submit_summary(reader, session, text, START + timedelta(minutes=25))
    assert await wiring.reading.pages_complete(reader, session, "en") is None


async def is_assessed(wiring: Wiring, reader: AccountId, session: ReadingSessionId) -> bool:
    view = await wiring.reading.get(reader, session)
    assert isinstance(view, ReadingSessionView)
    assert view.quiz is not None
    return bool(view.quiz.questions)


async def work_until_idle(wiring: Wiring) -> None:
    """Run the background work until nothing is due."""
    with pytest.raises(EndOfTestError):
        await assess_pending(wiring.assessment, IDLE_SECONDS, Pauses(limit=1).pause)


@pytest.mark.requirement("ASM-002")
async def test_a_pending_assessment_is_made_in_the_background(
    wiring: Wiring, reader: AccountId
) -> None:
    await summarize(wiring, reader, SESSION, TEXT)

    task = asyncio.create_task(assess_pending(wiring.assessment, idle_seconds=0.001))
    assessed = await is_assessed(wiring, reader, SESSION)
    for _attempt in range(1000):
        if assessed:
            break
        await asyncio.sleep(0.001)
        assessed = await is_assessed(wiring, reader, SESSION)
    _ = task.cancel()

    assert assessed


@pytest.mark.requirement("ASM-009")
async def test_a_fault_in_background_work_is_logged_and_the_work_goes_on(
    wiring: Wiring, reader: AccountId, caplog: pytest.LogCaptureFixture
) -> None:
    await summarize(wiring, reader, SESSION, TEXT)
    await summarize(wiring, reader, OTHER_SESSION, OTHER_TEXT)
    faulty = replace(wiring, assessor=FaultyAssessor(faulty=TEXT))
    pauses = Pauses(limit=2)

    with pytest.raises(EndOfTestError):
        await assess_pending(faulty.assessment, IDLE_SECONDS, pauses.pause)

    (error,) = [record for record in caplog.records if record.levelno == logging.ERROR]
    assert line_of(error)["event"] == "background_work_failed"
    assert '"class": "RuntimeError"' in JsonLines().format(error)
    assert not await is_assessed(wiring, reader, SESSION)
    assert await is_assessed(wiring, reader, OTHER_SESSION)


@pytest.mark.requirement("ASM-009")
async def test_the_wait_grows_while_faults_repeat_up_to_a_limit(
    wiring: Wiring, caplog: pytest.LogCaptureFixture
) -> None:
    unreachable = replace(wiring, database=UnreachableDatabase())
    pauses = Pauses(limit=12)

    with pytest.raises(EndOfTestError):
        await assess_pending(unreachable.assessment, IDLE_SECONDS, pauses.pause)

    assert pauses.seconds[:4] == [4.0, 8.0, 16.0, 32.0]
    assert pauses.seconds == sorted(pauses.seconds)
    assert pauses.seconds[-1] == LONGEST_FAULT_WAIT_SECONDS
    assert len([record for record in caplog.records if record.levelno == logging.ERROR]) == 12


@pytest.mark.requirement("ASM-009")
async def test_the_wait_is_short_again_after_work_without_a_fault(
    wiring: Wiring, reader: AccountId
) -> None:
    await summarize(wiring, reader, SESSION, TEXT)
    faulty = replace(wiring, assessor=FaultyAssessor(faulty=TEXT))
    pauses = Pauses(limit=3)

    with pytest.raises(EndOfTestError):
        await assess_pending(faulty.assessment, IDLE_SECONDS, pauses.pause)

    assert pauses.seconds == [4.0, IDLE_SECONDS, IDLE_SECONDS]


async def test_a_postponed_assessment_is_logged_with_its_code_and_its_attempts(
    wiring: Wiring, reader: AccountId, caplog: pytest.LogCaptureFixture
) -> None:
    await summarize(wiring, reader, SESSION, TEXT)
    unavailable: Rejected[AssessorRejection] = Rejected("assessor_unavailable")
    down = replace(wiring, assessor=ScriptedAssessor(answers=[unavailable]))

    with caplog.at_level(logging.WARNING):
        await work_until_idle(down)

    (record,) = [record for record in caplog.records if record.name == LOGGER]
    line = line_of(record)
    assert line["event"] == "assessment_postponed"
    assert line["level"] == "warning"
    assert line["code"] == "assessor_unavailable"
    assert str(line["reading_session"]) == str(SESSION)
    assert line["attempts"] == 1
    assert TEXT not in JsonLines().format(record)
    assert PAGE not in JsonLines().format(record)


async def postponed_lines(
    wiring: Wiring, caplog: pytest.LogCaptureFixture, attempts: int
) -> list[dict[str, object]]:
    """The lines of a number of attempts in a row that the worker does not answer."""
    unavailable: Rejected[AssessorRejection] = Rejected("assessor_unavailable")
    clock = FixedClock(START + timedelta(hours=1))
    down = replace(wiring, assessor=ScriptedAssessor(answers=[unavailable] * attempts), clock=clock)

    with pytest.raises(EndOfTestError):
        await assess_pending(down.assessment, IDLE_SECONDS, LongPauses(clock, limit=attempts).pause)

    return [line_of(record) for record in caplog.records if record.name == LOGGER]


@pytest.mark.requirement("ASM-010")
async def test_a_given_up_assessment_is_logged_at_level_error(
    wiring: Wiring, reader: AccountId, caplog: pytest.LogCaptureFixture
) -> None:
    await summarize(wiring, reader, SESSION, TEXT)

    lines = await postponed_lines(wiring, caplog, attempts=5)

    assert [line["attempts"] for line in lines] == [1, 2, 3, 4, 5]
    assert [line["level"] for line in lines] == [*["warning"] * 4, "error"]
    assert [line["event"] for line in lines] == [
        *["assessment_postponed"] * 4,
        "assessment_given_up",
    ]


@pytest.mark.requirement("LOG-002")
async def test_the_lines_of_each_attempt_hold_an_id_of_its_own(
    wiring: Wiring, reader: AccountId, caplog: pytest.LogCaptureFixture
) -> None:
    await summarize(wiring, reader, SESSION, TEXT)

    first, second = await postponed_lines(wiring, caplog, attempts=2)

    assert isinstance(first["request_id"], UUID)
    assert isinstance(second["request_id"], UUID)
    assert first["request_id"] != second["request_id"]


@pytest.mark.requirement("LOG-002")
async def test_the_line_of_a_fault_in_background_work_holds_the_id_of_the_attempt(
    wiring: Wiring, reader: AccountId, caplog: pytest.LogCaptureFixture
) -> None:
    await summarize(wiring, reader, SESSION, TEXT)
    faulty = replace(wiring, assessor=FaultyAssessor(faulty=TEXT))

    with pytest.raises(EndOfTestError):
        await assess_pending(faulty.assessment, IDLE_SECONDS, Pauses(limit=1).pause)

    (error,) = [record for record in caplog.records if record.levelno == logging.ERROR]
    assert isinstance(line_of(error)["request_id"], UUID)


async def test_work_without_a_fault_writes_no_line_at_level_error(
    wiring: Wiring, reader: AccountId, caplog: pytest.LogCaptureFixture
) -> None:
    await summarize(wiring, reader, SESSION, TEXT)

    await work_until_idle(wiring)

    assert [record for record in caplog.records if record.levelno >= logging.WARNING] == []
    assert await is_assessed(wiring, reader, SESSION)
