"""The hard words of a passage.

The answer of a model is checked against the worker contract. A reader waits
and can type their words, so a model is asked once. A log line holds no text.
"""

import asyncio

from pydantic import ValidationError

from dogear_logs.events import get_logger
from dogear_worker.hard_word_instructions import HARD_WORDS, VERSION
from dogear_worker.ports import BrokenOutput, HardWordFinder, ProviderUnavailable, WordsFound
from dogear_worker.rubrics import ages_of
from dogear_worker.story_note_instructions import MATERIAL, language_name
from dogear_worker.story_notes import tagged
from dogear_worker_contract.assessment import WORD_MAX_LENGTH
from dogear_worker_contract.hard_words import (
    HARD_WORDS_MAX,
    HardWordsRequest,
    HardWordsResponse,
)

logger = get_logger(__name__)
# A reader waits, and it ends before the time limit of the core server.
TIME_LIMIT_SECONDS = 12.0


def bounded(found: WordsFound, most: int) -> list[str]:
    """The words that the worker contract holds, without the space around them."""
    stripped = (word.strip() for word in found.words)
    return [word for word in stripped if word and len(word) <= WORD_MAX_LENGTH][:most]


def checked(found: WordsFound) -> HardWordsResponse | BrokenOutput:
    try:
        return HardWordsResponse(
            words=bounded(found, HARD_WORDS_MAX),
            model_id=found.model_id,
            instructions_version=VERSION,
        )
    except ValidationError:
        return BrokenOutput(("output: the answer of the contract",))


async def find_hard_words(
    finder: HardWordFinder, request: HardWordsRequest, *, time_limit: float = TIME_LIMIT_SECONDS
) -> HardWordsResponse | ProviderUnavailable:
    instructions = (
        HARD_WORDS.format(
            book=language_name(request.language),
            ages=ages_of(request.youngest, request.oldest),
        )
        + MATERIAL
    )
    material = tagged("passage", "\n\n".join(request.passage))
    try:
        async with asyncio.timeout(time_limit):
            output = await finder.find_words(instructions, material)
    except TimeoutError:
        logger.warning("hard_word_finder_out_of_time")
        return ProviderUnavailable()
    if isinstance(output, ProviderUnavailable):
        return output
    answer = output if isinstance(output, BrokenOutput) else checked(output)
    if isinstance(answer, BrokenOutput):
        logger.warning("hard_word_finder_output_outside_format")
        return ProviderUnavailable()
    return answer
