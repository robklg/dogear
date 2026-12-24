"""The check whether the text runs on over one page break.

A model that breaks the format is asked again with the rules that it broke, a
bounded number of times. A log line holds a number, never the text of a page.
"""

import asyncio
from collections.abc import Sequence

from dogear_logs.events import get_logger
from dogear_worker.page_break_instructions import PAGE_BREAK, VERSION, material_of
from dogear_worker.ports import BreakChecked, PageBreakChecker, ProviderUnavailable
from dogear_worker.story_note_instructions import language_name
from dogear_worker_contract.page_break import PageBreakRequest, PageBreakResponse

logger = get_logger(__name__)
ATTEMPTS = 2
# All attempts together. It ends before the time limit of the core server.
TIME_LIMIT_SECONDS = 7.0
BROKEN = "\nYour answer before this one broke these rules: {rules}. Keep them this time."


async def check_page_break(
    checker: PageBreakChecker,
    request: PageBreakRequest,
    *,
    time_limit: float = TIME_LIMIT_SECONDS,
) -> PageBreakResponse | ProviderUnavailable:
    instructions = PAGE_BREAK.format(book=language_name(request.language))
    material = material_of(request.first, request.second)
    try:
        async with asyncio.timeout(time_limit):
            return await attempted(checker, instructions, material)
    except TimeoutError:
        logger.warning("page_break_checker_out_of_time")
        return ProviderUnavailable()


async def attempted(
    checker: PageBreakChecker, instructions: str, material: str
) -> PageBreakResponse | ProviderUnavailable:
    broken: Sequence[str] = ()
    for attempt in range(1, ATTEMPTS + 1):
        asked = instructions + (BROKEN.format(rules="; ".join(broken)) if broken else "")
        output = await checker.check_break(asked, material)
        if isinstance(output, ProviderUnavailable):
            return output
        if isinstance(output, BreakChecked):
            return PageBreakResponse(
                answer=output.answer, model_id=output.model_id, instructions_version=VERSION
            )
        logger.warning("page_break_checker_output_outside_format", attempt=attempt)
        broken = output.rules
    return ProviderUnavailable()
