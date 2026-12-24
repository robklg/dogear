"""The reading of the pages on one photo.

The answer of a model is checked against the worker contract. A model that
breaks the format is asked again with the rules that it broke, a bounded
number of times. A log line holds a number, never the text of a page.
"""

import asyncio
from collections.abc import Mapping, Sequence
from dataclasses import asdict

from pydantic import ValidationError

from dogear_logs.events import get_logger
from dogear_worker.ports import BrokenOutput, PageReader, PagesRead, ProviderUnavailable
from dogear_worker_contract.page_reading import PageReadingResponse, ReadPage

logger = get_logger(__name__)
ATTEMPTS = 2
# All attempts together. It ends before the time limit of the core server.
TIME_LIMIT_SECONDS = 45.0
RULES = {
    "too_long": "at most {max_length}",
    "string_too_long": "at most {max_length} characters",
    "string_too_short": "at least {min_length} characters",
    "greater_than_equal": "at least {ge}",
    "less_than_equal": "at most {le}",
    "literal_error": "one of {expected}",
}


def broken_rule(location: tuple[int | str, ...], kind: str, limits: Mapping[str, object]) -> str:
    """The rule that a field breaks, without its value."""
    where = ".".join(part for part in location if isinstance(part, str)) or "output"
    rule = RULES.get(kind)
    return f"{where}: {kind if rule is None else rule.format_map(limits)}"


def checked(read: PagesRead) -> PageReadingResponse | BrokenOutput:
    try:
        pages = [ReadPage.model_validate(asdict(page)) for page in read.pages if page.text.strip()]
        return PageReadingResponse(pages=pages, model_id=read.model_id)
    except ValidationError as error:
        rules = (
            broken_rule(each["loc"], each["type"], each.get("ctx", {})) for each in error.errors()
        )
        return BrokenOutput(tuple(rules))


async def read_pages(
    reader: PageReader,
    content: bytes,
    media_type: str,
    language: str,
    *,
    time_limit: float = TIME_LIMIT_SECONDS,
) -> PageReadingResponse | ProviderUnavailable:
    try:
        async with asyncio.timeout(time_limit):
            return await attempted(reader, content, media_type, language)
    except TimeoutError:
        logger.warning("page_reader_out_of_time")
        return ProviderUnavailable()


async def attempted(
    reader: PageReader, content: bytes, media_type: str, language: str
) -> PageReadingResponse | ProviderUnavailable:
    broken: Sequence[str] = ()
    for attempt in range(1, ATTEMPTS + 1):
        output = await reader.read_pages(content, media_type, language, broken)
        if isinstance(output, ProviderUnavailable):
            return output
        answer = output if isinstance(output, BrokenOutput) else checked(output)
        if isinstance(answer, PageReadingResponse):
            return answer
        logger.warning("page_reader_output_outside_format", attempt=attempt)
        broken = answer.rules
    return ProviderUnavailable()
