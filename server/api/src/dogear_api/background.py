"""Work that the core server does without a request: assessing pending summaries."""

import asyncio
import logging

from dogear_application.assessment import AssessmentUseCases

logger = logging.getLogger(__name__)


async def assess_pending_summaries(
    use_cases: AssessmentUseCases, idle_seconds: float = 2.0
) -> None:
    """Assess pending summaries until cancelled. A failure is logged and the work goes on."""
    while True:
        try:
            handled = await use_cases.assess_next()
        except Exception:
            logger.exception("assessing a pending summary failed")
            handled = False
        if not handled:
            await asyncio.sleep(idle_seconds)
