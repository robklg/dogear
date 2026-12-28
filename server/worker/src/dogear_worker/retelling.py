"""The retelling of the story notes of one reading session.

The answer of a model is checked against the worker contract. A model that
breaks the format is asked again with the rules that it broke, a bounded
number of times. A log line holds a number, never a text.
"""

import asyncio
from collections.abc import Sequence

from pydantic import ValidationError

from dogear_logs.events import get_logger
from dogear_worker.page_reading import broken_rule
from dogear_worker.ports import BrokenOutput, ProviderUnavailable, Reteller, Told
from dogear_worker.retelling_instructions import RETELLING, VERSION
from dogear_worker.rubrics import ages_of
from dogear_worker.story_note_instructions import MATERIAL, language_name
from dogear_worker.story_notes import ATTEMPTS, BROKEN, tagged
from dogear_worker_contract.retelling import RetellingRequest, RetellingResponse

logger = get_logger(__name__)
# All attempts together. A reader waits, and it ends before the time limit of the core server.
TIME_LIMIT_SECONDS = 40.0


def checked(told: Told) -> RetellingResponse | BrokenOutput:
    try:
        return RetellingResponse(
            text=told.text.strip(), model_id=told.model_id, instructions_version=VERSION
        )
    except ValidationError as error:
        rules = (
            broken_rule(each["loc"], each["type"], each.get("ctx", {})) for each in error.errors()
        )
        return BrokenOutput(tuple(dict.fromkeys(rules)))


def instructions_of(request: RetellingRequest) -> str:
    reader = "A reader"
    if request.youngest is not None:
        reader += f" {ages_of(request.youngest, request.oldest)}"
    return RETELLING.format(reader=reader, language=language_name(request.language)) + MATERIAL


def material_of(request: RetellingRequest) -> str:
    """One line for each note. A heading would say what kind of text it was."""
    notes = request.notes
    lines = [
        *(
            f"- {event.what}" + (f" (why: {event.why})" if event.why else "")
            for event in notes.events
        ),
        *(f"- {one.who}: {one.what}" for one in notes.characters),
        *(f"- {one.question}" for one in notes.open_questions),
    ]
    return tagged("notes", "\n".join(lines))


async def retell(
    reteller: Reteller, request: RetellingRequest, *, time_limit: float = TIME_LIMIT_SECONDS
) -> RetellingResponse | ProviderUnavailable:
    try:
        async with asyncio.timeout(time_limit):
            return await attempted(reteller, instructions_of(request), material_of(request))
    except TimeoutError:
        logger.warning("reteller_out_of_time")
        return ProviderUnavailable()


async def attempted(
    reteller: Reteller, instructions: str, material: str
) -> RetellingResponse | ProviderUnavailable:
    broken: Sequence[str] = ()
    for attempt in range(1, ATTEMPTS + 1):
        asked = instructions + (BROKEN.format(rules="; ".join(broken)) if broken else "")
        output = await reteller.retell(asked, material)
        if isinstance(output, ProviderUnavailable):
            return output
        answer = output if isinstance(output, BrokenOutput) else checked(output)
        if isinstance(answer, RetellingResponse):
            return answer
        logger.warning("reteller_output_outside_format", attempt=attempt)
        broken = answer.rules
    return ProviderUnavailable()
