"""The assessment of one reading session.

The answer of a model is checked against the worker contract. A model that
breaks the format is asked again with the rules that it broke, a bounded
number of times. A log line holds a number, never a text.
"""

import asyncio
from collections.abc import Sequence

from pydantic import ValidationError

from dogear_logs.events import get_logger
from dogear_worker.page_reading import broken_rule
from dogear_worker.ports import BrokenOutput, CheckWritten, LlmProvider, ProviderUnavailable
from dogear_worker.rubrics import VERSION, instructions_for
from dogear_worker.story_notes import BROKEN, material_of, tagged
from dogear_worker_contract.assessment import AssessmentRequest, AssessmentResponse

logger = get_logger(__name__)
ATTEMPTS = 2
# All attempts together. It ends before the time limit of the core server.
TIME_LIMIT_SECONDS = 100.0


def assessed_material(request: AssessmentRequest) -> str:
    """What happened before, the passage, and the summary where there is one."""
    summary = [] if request.summary is None else [tagged("summary", request.summary)]
    return "\n\n".join([material_of(request), *summary])


def checked(request: AssessmentRequest, written: CheckWritten) -> AssessmentResponse | BrokenOutput:
    answer = written.check.model_dump(mode="json")
    if request.summary is None:
        answer |= {"misunderstandings": [], "missing": []}
    asked = {
        "basic_questions": request.basic_questions,
        "inferential_questions": request.inferential_questions,
    }
    answer |= {name: [] for name, number in asked.items() if not number}
    try:
        response = AssessmentResponse.model_validate(
            answer | {"model_id": written.model_id, "rubric_version": VERSION}
        )
    except ValidationError as error:
        rules = (
            broken_rule(each["loc"], each["type"], each.get("ctx", {})) for each in error.errors()
        )
        return BrokenOutput(tuple(dict.fromkeys(rules)))
    written_of = {
        "basic_questions": len(response.basic_questions),
        "inferential_questions": len(response.inferential_questions),
    }
    wrong = tuple(
        f"{name}: exactly {number}" for name, number in asked.items() if written_of[name] != number
    )
    return BrokenOutput(wrong) if wrong else response


async def assess(
    provider: LlmProvider, request: AssessmentRequest, *, time_limit: float = TIME_LIMIT_SECONDS
) -> AssessmentResponse | ProviderUnavailable:
    try:
        async with asyncio.timeout(time_limit):
            return await attempted(provider, request)
    except TimeoutError:
        logger.warning("llm_provider_out_of_time")
        return ProviderUnavailable()


async def attempted(
    provider: LlmProvider, request: AssessmentRequest
) -> AssessmentResponse | ProviderUnavailable:
    instructions = instructions_for(request)
    material = assessed_material(request)
    broken: Sequence[str] = ()
    for attempt in range(1, ATTEMPTS + 1):
        asked = instructions + (BROKEN.format(rules="; ".join(broken)) if broken else "")
        output = await provider.check(request, asked, material)
        if isinstance(output, ProviderUnavailable):
            return output
        answer = output if isinstance(output, BrokenOutput) else checked(request, output)
        if isinstance(answer, AssessmentResponse):
            return answer
        logger.warning("llm_provider_output_outside_format", attempt=attempt)
        broken = answer.rules
    return ProviderUnavailable()
