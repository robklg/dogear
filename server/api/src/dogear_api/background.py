"""Work that the core server does without a request: assessing pending summaries."""

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from dogear_application.assessment import AssessmentUseCases, Postponed
from dogear_logs import request_id
from dogear_logs.events import get_logger

logger = get_logger(__name__)

LONGEST_FAULT_WAIT_SECONDS = 60.0
# Beyond this many faults in a row the doubled wait exceeds the longest one.
FAULTS_TO_LONGEST_WAIT = 5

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


def report(outcome: Postponed) -> None:
    """An outage is a warning. One that lasts is a fault that a person repairs."""
    write = logger.error if outcome.keeps_failing else logger.warning
    write(
        "assessment_postponed",
        code=outcome.code,
        summary=outcome.summary,
        attempts=outcome.attempts,
    )


async def assess_pending_summaries(
    use_cases: AssessmentUseCases, idle_seconds: float = 2.0, pause: Pause = asyncio.sleep
) -> None:
    """Assess pending summaries until cancelled.

    The loop catches every exception: a fault is logged and the work goes on,
    after a wait that grows while faults repeat. Each attempt has an ID of
    its own, which its log lines hold and the assessment worker receives.
    """
    faults = 0
    while True:
        with request_id.fresh():
            try:
                outcome = await use_cases.assess_next()
            except Exception:
                faults += 1
                logger.exception("background_work_failed")
                wait = fault_wait(idle_seconds, faults)
            else:
                faults = 0
                wait = idle_seconds if outcome is None else 0.0
                if isinstance(outcome, Postponed):
                    report(outcome)
        if wait:
            await pause(wait)
