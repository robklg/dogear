import asyncio
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import override

import pytest

from dogear_logs.lines import JsonLines
from dogear_worker.page_reading import ATTEMPTS, read_pages
from dogear_worker.ports import BrokenOutput, PageRead, PageReader, PagesRead, ProviderUnavailable
from dogear_worker_contract.page_reading import (
    Framing,
    Legibility,
    PageReadingResponse,
    ReadPage,
)


def page(
    number: int | None, text: str, framing: str = "whole", legibility: str = "clear"
) -> PageRead:
    return PageRead(number=number, text=text, framing=framing, legibility=legibility)


GOOD = PagesRead(
    pages=[page(12, "The fox waits."), page(None, "The end.", "partial", "partly")],
    model_id="model-a",
)
TOO_MANY = PagesRead(pages=[page(1, "a"), page(2, "b"), page(3, "c")], model_id="model-a")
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
        pages=[
            ReadPage(number=12, text="The fox waits.", framing="whole", legibility="clear"),
            ReadPage(number=None, text="The end.", framing="partial", legibility="partly"),
        ],
        model_id="model-a",
    )
    assert reader.told == [()]


@pytest.mark.requirement("SCAN-018")
@pytest.mark.parametrize("framing", ["whole", "partial", "clipped"])
@pytest.mark.parametrize("legibility", ["clear", "partly", "poor"])
async def test_a_page_is_answered_with_its_framing_and_its_legibility(
    framing: Framing, legibility: Legibility
) -> None:
    read_page = page(12, "The fox waits.", framing, legibility)

    answer = await read(ScriptedReader([PagesRead(pages=[read_page], model_id="m")]))

    assert isinstance(answer, PageReadingResponse)
    assert [(each.framing, each.legibility) for each in answer.pages] == [(framing, legibility)]


@pytest.mark.requirement("SCAN-032")
@pytest.mark.parametrize(
    ("framing", "legibility", "numbers"),
    [
        ("whole", "clear", [1, 2]),
        ("clipped", "clear", [2]),
        ("partial", "clear", [2]),
        ("whole", "partly", [2]),
        ("clipped", "poor", [2]),
    ],
)
async def test_a_page_without_text_is_answered_only_where_it_is_whole_and_clear(
    framing: Framing, legibility: Legibility, numbers: list[int]
) -> None:
    empty = page(1, "", framing, legibility)
    reader = ScriptedReader([PagesRead(pages=[empty, page(2, "Text.")], model_id="m")])

    answer = await read(reader)

    assert isinstance(answer, PageReadingResponse)
    assert [page.number for page in answer.pages] == numbers


@pytest.mark.requirement("SCAN-006")
@pytest.mark.parametrize(
    "empty", [page(None, "", "clipped"), page(None, ""), page(0, "")], ids=["cut", "third", "zero"]
)
async def test_an_empty_page_that_breaks_the_format_costs_no_text(empty: PageRead) -> None:
    pages = [empty, page(2, "Text."), page(3, "More.")]
    reader = ScriptedReader([PagesRead(pages=pages, model_id="m")])

    answer = await read(reader)

    assert isinstance(answer, PageReadingResponse)
    assert [page.number for page in answer.pages] == [2, 3]
    assert len(reader.told) == 1


@pytest.mark.requirement("SCAN-006")
@pytest.mark.parametrize(
    ("output", "rule"),
    [
        (TOO_MANY, "pages: at most 2"),
        (PagesRead(pages=[page(0, "Text.")], model_id="m"), "number: at least 1"),
        (
            PagesRead(pages=[page(1, "Text.", framing="cut")], model_id="m"),
            "framing: one of 'whole', 'partial' or 'clipped'",
        ),
        (
            PagesRead(pages=[page(1, "Text.", legibility="")], model_id="m"),
            "legibility: one of 'clear', 'partly' or 'poor'",
        ),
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
    broken = PagesRead(pages=[page(0, SENTENCE, framing=SENTENCE)], model_id="m")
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
