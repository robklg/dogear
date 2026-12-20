"""Work that the core server does without a request: assessing pending summaries."""

import asyncio
from collections.abc import Awaitable, Callable

from dogear_application.assessment import AssessmentUseCases, Postponed
from dogear_logs.events import get_logger

logger = get_logger(__name__)

LONGEST_FAULT_WAIT_SECONDS = 60.0
# Beyond this many faults in a row the doubled wait exceeds the longest one.
FAULTS_TO_LONGEST_WAIT = 5

type Pause = Callable[[float], Awaitable[None]]


def fault_wait(idle_seconds: float, faults: int) -> float:
    """The wait after a fault doubles with every fault in a row, up to a limit."""
    if faults >= FAULTS_TO_LONGEST_WAIT:
        return LONGEST_FAULT_WAIT_SECONDS
    return min(idle_seconds * (1 << faults), LONGEST_FAULT_WAIT_SECONDS)


async def assess_pending_summaries(
    use_cases: AssessmentUseCases, idle_seconds: float = 2.0, pause: Pause = asyncio.sleep
) -> None:
    """Assess pending summaries until cancelled.

    The loop catches every exception: a fault is logged and the work goes on,
    after a wait that grows while faults repeat.
    """
    faults = 0
    while True:
        try:
            outcome = await use_cases.assess_next()
        except Exception:
            faults += 1
            logger.exception("background_work_failed")
            await pause(fault_wait(idle_seconds, faults))
            continue
        faults = 0
        if outcome is None:
            await pause(idle_seconds)
        elif isinstance(outcome, Postponed):
            logger.warning(
                "assessment_postponed",
                code=outcome.code,
                summary=outcome.summary,
                attempts=outcome.attempts,
            )
