import asyncio
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import override

import pytest

from dogear_logs.lines import JsonLines
from dogear_worker.page_reading import ATTEMPTS, read_pages
from dogear_worker.ports import BrokenOutput, PageReader, PagesRead, ProviderUnavailable
from dogear_worker_contract.page_reading import PageReadingResponse, ReadPage

GOOD = PagesRead(pages=[(12, "The fox waits."), (None, "The end.")], model_id="model-a")
TOO_MANY = PagesRead(pages=[(1, "a"), (2, "b"), (3, "c")], model_id="model-a")
SENTENCE = "a sentence of the book"


@dataclass(slots=True)
class ScriptedReader(PageReader):
    answers: list[PagesRead | BrokenOutput | ProviderUnavailable]
    told: list[tuple[str, ...]] = field(default_factory=list)

    @override
    async def read_pages(
        self, content: bytes, media_type: str, language: str, broken: Sequence[str]
    ) -> PagesRead | BrokenOutput | ProviderUnavailable:
        self.told.append(tuple(broken))
        return self.answers.pop(0)


async def read(reader: ScriptedReader) -> PageReadingResponse | ProviderUnavailable:
    return await read_pages(reader, b"photo", "image/jpeg", "en")


async def test_pages_that_keep_the_format_are_answered() -> None:
    reader = ScriptedReader([GOOD])

    answer = await read(reader)

    assert answer == PageReadingResponse(
        pages=[ReadPage(number=12, text="The fox waits."), ReadPage(number=None, text="The end.")],
        model_id="model-a",
    )
    assert reader.told == [()]


async def test_a_page_without_text_is_left_out() -> None:
    reader = ScriptedReader([PagesRead(pages=[(1, "  "), (2, "Text.")], model_id="m")])

    answer = await read(reader)

    assert isinstance(answer, PageReadingResponse)
    assert [page.number for page in answer.pages] == [2]


@pytest.mark.requirement("SCAN-006")
@pytest.mark.parametrize(
    ("output", "rule"),
    [
        (TOO_MANY, "pages: at most 2"),
        (PagesRead(pages=[(0, "Text.")], model_id="m"), "number: at least 1"),
        (BrokenOutput(("the output is not the JSON of the format",)), "the output is not the JSON"),
    ],
)
async def test_output_that_breaks_the_format_is_asked_again_naming_the_broken_rule(
    output: PagesRead | BrokenOutput, rule: str
) -> None:
    reader = ScriptedReader([output, GOOD])

    answer = await read(reader)

    assert isinstance(answer, PageReadingResponse)
    assert len(reader.told) == 2
    assert any(rule in broken for broken in reader.told[1])


@pytest.mark.requirement("SCAN-006")
async def test_output_that_keeps_breaking_the_format_is_unavailable(
    caplog: pytest.LogCaptureFixture,
) -> None:
    broken = PagesRead(pages=[(0, SENTENCE)], model_id="m")
    reader = ScriptedReader([broken] * ATTEMPTS)

    assert await read(reader) == ProviderUnavailable()
    assert len(reader.told) == ATTEMPTS == 2
    assert caplog.records
    assert all(SENTENCE not in JsonLines().format(record) for record in caplog.records)


class SilentReader(PageReader):
    @override
    async def read_pages(
        self, content: bytes, media_type: str, language: str, broken: Sequence[str]
    ) -> PagesRead | BrokenOutput | ProviderUnavailable:
        _ = await asyncio.Event().wait()
        return ProviderUnavailable()


@pytest.mark.requirement("SCAN-006")
async def test_a_reader_that_takes_too_long_is_unavailable() -> None:
    answer = await read_pages(SilentReader(), b"photo", "image/jpeg", "en", time_limit=0.01)

    assert answer == ProviderUnavailable()


@pytest.mark.requirement("SCAN-006")
async def test_an_outage_of_the_reader_is_not_asked_again() -> None:
    reader = ScriptedReader([ProviderUnavailable()])

    assert await read(reader) == ProviderUnavailable()
    assert len(reader.told) == 1
