"""Work that the core server does without a request: assessments, story notes and deletions."""

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import assert_never

from dogear_application import story_notes
from dogear_application.assessment import AssessmentUseCases, GivenUp, Postponed
from dogear_application.kept import KeptUseCases
from dogear_logs import request_id
from dogear_logs.events import get_logger

logger = get_logger(__name__)

LONGEST_FAULT_WAIT_SECONDS = 60.0
# Beyond this many faults in a row the doubled wait exceeds the longest one.
FAULTS_TO_LONGEST_WAIT = 5
# What is past its retention period goes within an hour, a looked-up word too.
SECONDS_BETWEEN_DELETIONS = 3600.0

type Pause = Callable[[float], Awaitable[None]]


@dataclass(slots=True)
class BackgroundWork:
    """The task of the background work, once the server has started it."""

    task: asyncio.Task[None] | None = None

    @property
    def stopped(self) -> bool:
        """The work was started and has ended, which only a defect brings about."""
        return self.task is not None and self.task.done()


def fault_wait(idle_seconds: float, faults: int) -> float:
    """The wait after a fault doubles with every fault in a row, up to a limit."""
    if faults >= FAULTS_TO_LONGEST_WAIT:
        return LONGEST_FAULT_WAIT_SECONDS
    return min(idle_seconds * (1 << faults), LONGEST_FAULT_WAIT_SECONDS)


def report(outcome: Postponed | GivenUp) -> None:
    """An outage is a warning. A given-up assessment is a fault that a person repairs."""
    match outcome:
        case Postponed():
            logger.warning(
                "assessment_postponed",
                code=outcome.code,
                reading_session=outcome.session,
                attempts=outcome.attempts,
            )
        case GivenUp():
            logger.error(
                "assessment_given_up",
                code=outcome.code,
                reading_session=outcome.session,
                attempts=outcome.attempts,
            )
        case _:
            assert_never(outcome)


def report_notes(outcome: story_notes.Postponed) -> None:
    write = logger.error if outcome.keeps_failing else logger.warning
    write(
        "story_notes_postponed",
        code=outcome.code,
        reading_session=outcome.session,
        attempts=outcome.attempts,
    )


async def work_through(
    step: Callable[[], Awaitable[bool]], idle_seconds: float, pause: Pause
) -> None:
    """Take one step after another until cancelled; a step says whether it found work.

    The loop catches every exception: a fault is logged and the work goes on,
    after a wait that grows while faults repeat. Each attempt has an ID of
    its own, which its log lines hold and the assessment worker receives.
    """
    faults = 0
    while True:
        with request_id.fresh():
            try:
                found = await step()
            except Exception:
                faults += 1
                logger.exception("background_work_failed")
                wait = fault_wait(idle_seconds, faults)
            else:
                faults = 0
                wait = 0.0 if found else idle_seconds
        if wait:
            await pause(wait)


async def assess_pending(
    use_cases: AssessmentUseCases, idle_seconds: float = 2.0, pause: Pause = asyncio.sleep
) -> None:
    """Make pending assessments until cancelled."""

    async def step() -> bool:
        outcome = await use_cases.assess_next()
        if isinstance(outcome, Postponed | GivenUp):
            report(outcome)
        return outcome is not None

    await work_through(step, idle_seconds, pause)


async def write_pending_story_notes(
    use_cases: story_notes.StoryNoteUseCases,
    idle_seconds: float = 1.0,
    pause: Pause = asyncio.sleep,
) -> None:
    """Have pending story notes written until cancelled."""

    async def step() -> bool:
        outcome = await use_cases.write_next()
        if isinstance(outcome, story_notes.Postponed):
            report_notes(outcome)
        return outcome is not None

    await work_through(step, idle_seconds, pause)


async def forget_kept(
    use_cases: KeptUseCases,
    idle_seconds: float = SECONDS_BETWEEN_DELETIONS,
    pause: Pause = asyncio.sleep,
) -> None:
    """Delete what was kept too long, looked-up words included, at the start and each hour.

    It runs until it is cancelled.
    """

    async def step() -> bool:
        gone = await use_cases.forget()
        if gone.photos or gone.answers:
            logger.info("kept_records_deleted", photos=gone.photos, answers=gone.answers)
        return False

    await work_through(step, idle_seconds, pause)


async def run_background_work(
    assessment: AssessmentUseCases,
    notes: story_notes.StoryNoteUseCases,
    kept: KeptUseCases,
    idle_seconds: float | None = None,
) -> None:
    """Run the kinds of work side by side, so that none waits for another.

    When one of them ends, the others are cancelled and the whole work has ended.
    """
    async with asyncio.TaskGroup() as group:
        if idle_seconds is None:
            _ = group.create_task(assess_pending(assessment))
            _ = group.create_task(write_pending_story_notes(notes))
            _ = group.create_task(forget_kept(kept))
        else:
            _ = group.create_task(assess_pending(assessment, idle_seconds))
            _ = group.create_task(write_pending_story_notes(notes, idle_seconds))
            _ = group.create_task(forget_kept(kept, idle_seconds))
