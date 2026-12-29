"""The assessment of one reading session.

The answer of a model is checked against the worker contract. A model that
breaks the format is asked again with the rules that it broke, a bounded
number of times. A log line holds a number, never a text.

Where the app language is not the book language, the questions get a rewording
by a request that sees them and not the passage. It changes their words alone,
and a question whose rewording is not usable stays as it was written.
"""

import asyncio
import unicodedata
from collections.abc import Mapping, Sequence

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
from dogear_worker.rewording_instructions import VERSION as REWORDING_VERSION
from dogear_worker.rewording_instructions import (
    RewordedQuestion,
    questions_material,
    rewording_for,
)
from dogear_worker.rubrics import VERSION, ages_of, instructions_for
from dogear_worker.story_notes import BROKEN, material_of, tagged
from dogear_worker_contract.assessment import (
    ASKED_WORDS_MAX,
    AskedQuestion,
    AssessmentRequest,
    AssessmentResponse,
)
from dogear_worker_contract.assessment import ExplainedWord as ContractWord
from dogear_worker_contract.assessment import GeneralWord as ContractGeneralWord
from dogear_worker_contract.message import Message

logger = get_logger(__name__)
ATTEMPTS = 2
# All attempts and the rewording together. It ends before the time limit of the core server.
TIME_LIMIT_SECONDS = 100.0
# The one request of a rewording, out of the time of the assessment.
REWORDING_SECONDS = 20.0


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
    deadline = asyncio.get_running_loop().time() + time_limit
    try:
        async with asyncio.timeout_at(deadline):
            answer = await attempted(provider, request)
    except TimeoutError:
        logger.warning("llm_provider_out_of_time")
        return ProviderUnavailable()
    if isinstance(answer, ProviderUnavailable):
        return answer
    # Outside the `try`: a rewording that runs out of time costs no assessment.
    return await after_rewording(provider, request, answer, deadline=deadline)


def usable_rewordings(
    answer: AssessmentResponse, items: Sequence[RewordedQuestion]
) -> dict[int, AskedQuestion]:
    """The reworded questions that can be asked, by their number.

    The numbers are those of the material: from 1, the basic questions first. A
    question keeps what the first request decided: the right option and the quote.
    A number that is given twice is taken from neither. A blank text and options
    that are not all different are taken from none: the core server asks no such
    question, and an assessment with too few questions is lost.
    """
    written = [*answer.basic_questions, *answer.inferential_questions]
    given = [item.number for item in items]
    usable: dict[int, AskedQuestion] = {}
    for item in items:
        if not 1 <= item.number <= len(written) or given.count(item.number) > 1:
            continue
        different = {option.strip().casefold() for option in item.options} - {""}
        if not item.question.strip() or len(different) != len(item.options):
            continue
        first = written[item.number - 1]
        try:
            usable[item.number] = AskedQuestion(
                question=item.question,
                options=list(item.options),
                answer=first.answer,
                passage_quote=first.passage_quote,
            )
        except ValidationError:
            continue
    return usable


def with_rewordings(
    answer: AssessmentResponse, usable: Mapping[int, AskedQuestion]
) -> AssessmentResponse:
    """The answer with each question in the words of its rewording, and its origin."""
    if not usable:
        return answer
    basic = len(answer.basic_questions)
    return answer.model_copy(
        update={
            "basic_questions": [
                usable.get(number, asked)
                for number, asked in enumerate(answer.basic_questions, start=1)
            ],
            "inferential_questions": [
                usable.get(number, asked)
                for number, asked in enumerate(answer.inferential_questions, start=basic + 1)
            ],
            "rubric_version": f"{VERSION}+{REWORDING_VERSION}",
        }
    )


def rewording_asked(
    request: AssessmentRequest, questions: Sequence[AskedQuestion]
) -> tuple[str, str]:
    """The instructions and the material of the rewording of these questions."""
    ages = ages_of(request.youngest, request.oldest)
    instructions = rewording_for(request.language, request.own_language, ages)
    return instructions, questions_material(questions)


async def after_rewording(
    provider: LlmProvider,
    request: AssessmentRequest,
    answer: AssessmentResponse,
    *,
    deadline: float,
) -> AssessmentResponse:
    """The answer, with the basic and inferential questions as a rewording gives them.

    `deadline` is a time of the running loop. Silence, a fault and a broken
    answer keep the questions as they were written.
    """
    questions = [*answer.basic_questions, *answer.inferential_questions]
    if request.language == request.own_language or not questions:
        return answer
    end = min(deadline, asyncio.get_running_loop().time() + REWORDING_SECONDS)
    try:
        async with asyncio.timeout_at(end):
            output = await provider.reword(*rewording_asked(request, questions))
    except TimeoutError:
        logger.warning("rewording_out_of_time")
        return answer
    if isinstance(output, BrokenOutput):
        logger.warning("rewording_outside_format")
        return answer
    if isinstance(output, ProviderUnavailable):
        return answer
    usable = usable_rewordings(answer, output.items)
    if len(usable) < len(questions):
        logger.warning("rewording_outside_format", kept=len(questions) - len(usable))
    return with_rewordings(answer, usable)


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
