"""The assessment of one reading session.

The answer of a model is checked against the worker contract. A model that
breaks the format is asked again with the rules that it broke, a bounded
number of times. A log line holds a number, never a text.
"""

import asyncio
import unicodedata
from collections.abc import Sequence

from pydantic import JsonValue, ValidationError

from dogear_logs.events import get_logger
from dogear_worker.check_format import (
    CheckWithGeneralWords,
    CheckWithWords,
    ExplainedWord,
    GeneralWord,
)
from dogear_worker.page_reading import broken_rule
from dogear_worker.ports import BrokenOutput, CheckWritten, LlmProvider, ProviderUnavailable
from dogear_worker.rubrics import VERSION, instructions_for
from dogear_worker.story_notes import BROKEN, material_of, tagged
from dogear_worker_contract.assessment import (
    ASKED_WORDS_MAX,
    AssessmentRequest,
    AssessmentResponse,
)
from dogear_worker_contract.assessment import ExplainedWord as ContractWord
from dogear_worker_contract.assessment import GeneralWord as ContractGeneralWord
from dogear_worker_contract.message import Message

logger = get_logger(__name__)
ATTEMPTS = 2
# All attempts together. It ends before the time limit of the core server.
TIME_LIMIT_SECONDS = 100.0


def assessed_material(request: AssessmentRequest) -> str:
    """What happened before, the passage, and each of the summary, the words, the general
    words and the dictionary entries where there are some."""
    summary = [] if request.summary is None else [tagged("summary", request.summary)]
    entries = "\n\n".join(f"word: {entry.word}\n{entry.text}" for entry in request.dictionary)
    blocks = (
        ("words", "\n".join(request.words)),
        ("general_words", "\n".join(request.general_words)),
        ("dictionary", entries),
    )
    named = [tagged(tag, text) for tag, text in blocks if text]
    return "\n\n".join([material_of(request), *summary, *named])


def usable_words(
    written: Sequence[ExplainedWord | GeneralWord], contract: type[Message]
) -> list[dict[str, JsonValue]]:
    """The entries that the worker contract holds. The others are left out."""
    usable: list[dict[str, JsonValue]] = []
    for each in written:
        entry = each.model_dump(mode="json")
        try:
            _ = contract.model_validate(entry)
        except ValidationError:
            logger.warning("llm_provider_word_outside_format")
            continue
        usable.append(entry)
    return usable[:ASKED_WORDS_MAX]


def letters_of(word: str) -> str:
    """The word in NFC, without case, spacing and punctuation. It takes at least every spelling
    that the core server takes for the word."""
    composed = unicodedata.normalize("NFC", word)
    return "".join(sign for sign in composed.casefold() if sign.isalnum())


def checked(request: AssessmentRequest, written: CheckWritten) -> AssessmentResponse | BrokenOutput:
    answer = written.check.model_dump(mode="json", exclude={"words", "general_words"})
    check = written.check
    words = check.words if request.words and isinstance(check, CheckWithWords) else ()
    entries = usable_words(words, ContractWord)
    answer |= {"words": entries} if entries else {}
    asked_general = {letters_of(word) for word in request.general_words}
    general = check.general_words if isinstance(check, CheckWithGeneralWords) else ()
    entries = usable_words(
        [each for each in general if letters_of(each.word) in asked_general], ContractGeneralWord
    )
    answer |= {"general_words": entries} if entries else {}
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
