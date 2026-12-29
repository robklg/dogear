"""The reading of the pages on one photo.

The answer of a model is checked against the worker contract. A model that
breaks the format is asked again with the rules that it broke, a bounded
number of times. A log line holds a number, never the text of a page.

A page that is called partial or clipped gets a second look at the same photo,
because that judgement changes between readings. A real cut that loses its mark
costs text, so doubt, silence and a fault keep the mark.
"""

import asyncio
from collections.abc import Mapping, Sequence
from dataclasses import asdict

from pydantic import ValidationError

from dogear_logs.events import get_logger
from dogear_worker.ports import BrokenOutput, PageRead, PageReader, PagesRead, ProviderUnavailable
from dogear_worker.second_look_instructions import PagePlace, place_of
from dogear_worker_contract.page_reading import PageReadingResponse, ReadPage

logger = get_logger(__name__)
ATTEMPTS = 2
# All attempts together. It ends before the time limit of the core server.
TIME_LIMIT_SECONDS = 45.0
# One second look, out of the time of the photo. A reader waits for it.
SECOND_LOOK_SECONDS = 10.0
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


def is_page(page: PageRead) -> bool:
    """Whether the page has text, or is certainly without: a picture or a blank page.

    A strip of a neighbouring page and a blurred page can look empty too.
    """
    return bool(page.text.strip()) or (page.framing == "whole" and page.legibility == "clear")


def checked(read: PagesRead) -> PageReadingResponse | BrokenOutput:
    """The answer, without the pages that have no text where one of those breaks the format."""
    answer = validated([page for page in read.pages if is_page(page)], read.model_id)
    with_text = [page for page in read.pages if page.text.strip()]
    if isinstance(answer, BrokenOutput) and with_text:
        return validated(with_text, read.model_id)
    return answer


def validated(read: Sequence[PageRead], model_id: str) -> PageReadingResponse | BrokenOutput:
    try:
        pages = [ReadPage.model_validate(asdict(page)) for page in read]
        return PageReadingResponse(pages=pages, model_id=model_id)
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
    deadline = asyncio.get_running_loop().time() + time_limit
    try:
        async with asyncio.timeout_at(deadline):
            answer = await attempted(reader, content, media_type, language)
    except TimeoutError:
        logger.warning("page_reader_out_of_time")
        return ProviderUnavailable()
    if isinstance(answer, ProviderUnavailable):
        return answer
    # Outside the `try`: a second look that runs out of time costs no page.
    return await after_second_look(reader, content, media_type, answer, deadline=deadline)


async def after_second_look(
    reader: PageReader,
    content: bytes,
    media_type: str,
    read: PageReadingResponse,
    *,
    deadline: float,
) -> PageReadingResponse:
    """The pages, with those as whole that a second look finds whole.

    `deadline` is a time of the running loop. The marked pages are looked at
    together.
    """
    marked = [index for index, page in enumerate(read.pages) if page.framing != "whole"]
    if not marked:
        return read
    found = await asyncio.gather(
        *(
            found_whole(reader, content, media_type, place_of(index, len(read.pages)), deadline)
            for index in marked
        )
    )
    pages = list(read.pages)
    for index, is_whole in zip(marked, found, strict=True):
        if is_whole:
            pages[index] = pages[index].model_copy(update={"framing": "whole"})
    return read.model_copy(update={"pages": pages})


async def found_whole(
    reader: PageReader, content: bytes, media_type: str, place: PagePlace, deadline: float
) -> bool:
    """Whether a second look found the page at this place whole, in its own time."""
    end = min(deadline, asyncio.get_running_loop().time() + SECOND_LOOK_SECONDS)
    try:
        async with asyncio.timeout_at(end):
            look = await reader.look_again(content, media_type, place)
    except TimeoutError:
        logger.warning("second_look_out_of_time")
        return False
    if isinstance(look, BrokenOutput):
        logger.warning("second_look_outside_format")
        return False
    return not isinstance(look, ProviderUnavailable) and look.is_whole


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
