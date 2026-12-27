"""The underlined words on a photo of pages.

The answer of a model is checked against the worker contract. A reader waits
for the photo, so a model is asked once. A log line holds no text.
"""

import asyncio

from pydantic import ValidationError

from dogear_logs.events import get_logger
from dogear_worker.hard_words import bounded
from dogear_worker.ports import BrokenOutput, ProviderUnavailable, UnderlineFinder, WordsFound
from dogear_worker.underline_instructions import VERSION
from dogear_worker_contract.underlines import UNDERLINED_MAX, UnderlinesResponse

logger = get_logger(__name__)
# It ends before the time limit of the core server.
TIME_LIMIT_SECONDS = 17.0


def checked(found: WordsFound) -> UnderlinesResponse | BrokenOutput:
    try:
        return UnderlinesResponse(
            words=bounded(found, UNDERLINED_MAX),
            model_id=found.model_id,
            instructions_version=VERSION,
        )
    except ValidationError:
        return BrokenOutput(("output: the answer of the contract",))


async def find_underlines(
    finder: UnderlineFinder,
    content: bytes,
    media_type: str,
    *,
    time_limit: float = TIME_LIMIT_SECONDS,
) -> UnderlinesResponse | ProviderUnavailable:
    try:
        async with asyncio.timeout(time_limit):
            output = await finder.find_underlines(content, media_type)
    except TimeoutError:
        logger.warning("underline_finder_out_of_time")
        return ProviderUnavailable()
    if isinstance(output, ProviderUnavailable):
        return output
    answer = output if isinstance(output, BrokenOutput) else checked(output)
    if isinstance(answer, BrokenOutput):
        logger.warning("underline_finder_output_outside_format")
        return ProviderUnavailable()
    return answer
