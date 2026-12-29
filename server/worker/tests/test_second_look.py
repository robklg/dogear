"""The second look at a page that the page reader called partial or clipped."""

import asyncio
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from itertools import product
from typing import override

import pytest

from dogear_logs.lines import JsonLines
from dogear_worker.page_reading import (
    SECOND_LOOK_SECONDS,
    TIME_LIMIT_SECONDS,
    after_second_look,
    read_pages,
)
from dogear_worker.ports import (
    BrokenOutput,
    LookedAgain,
    PageRead,
    PageReader,
    PagesRead,
    ProviderUnavailable,
)
from dogear_worker.second_look_instructions import (
    Edge,
    PagePlace,
    SecondLook,
    finds_whole,
    second_look_at,
)
from dogear_worker_contract.page_reading import PageReadingResponse, ReadPage

SENTENCE = "a sentence of the book"
ANSWERED = "an answer of the second look"
WHOLE = LookedAgain(is_whole=True, raw=None)
NOT_WHOLE = LookedAgain(is_whole=False, raw=None)
PLACES: tuple[PagePlace, ...] = ("only", "left", "right")

type Look = LookedAgain | BrokenOutput | ProviderUnavailable


def page(number: int | None, framing: str, text: str = SENTENCE) -> PageRead:
    return PageRead(number=number, text=text, framing=framing, legibility="partly")


def pages(*read: PageRead) -> PagesRead:
    return PagesRead(pages=read, model_id="model-a")


@dataclass
class Scripted(PageReader):
    """Reads the given pages and looks again by the place. A missing place never answers."""

    read: PagesRead
    looks: dict[PagePlace, Look] = field(default_factory=dict)
    asked: list[PagePlace] = field(default_factory=list)
    # How many second looks have to be running before one of them answers.
    together: int = 1
    all_asked: asyncio.Event = field(default_factory=asyncio.Event)
    on_read: Callable[[], None] = lambda: None

    @override
    async def read_pages(
        self, content: bytes, media_type: str, language: str, broken: Sequence[str]
    ) -> PagesRead | BrokenOutput | ProviderUnavailable:
        self.on_read()
        return self.read

    @override
    async def look_again(self, content: bytes, media_type: str, place: PagePlace) -> Look:
        self.asked.append(place)
        if len(self.asked) >= self.together:
            self.all_asked.set()
        _ = await self.all_asked.wait()
        look = self.looks.get(place)
        if look is None:
            _ = await asyncio.Event().wait()
            return ProviderUnavailable()
        return look


async def read(reader: PageReader, time_limit: float = 1.0) -> PageReadingResponse:
    answer = await read_pages(reader, b"photo", "image/jpeg", "en", time_limit=time_limit)
    assert isinstance(answer, PageReadingResponse)
    return answer


def framings(answer: PageReadingResponse) -> list[str]:
    return [each.framing for each in answer.pages]


async def looked_at(reader: Scripted, seconds: float) -> PageReadingResponse:
    """The pages of the reader after the second look, with this much time left."""
    answer = PageReadingResponse(
        pages=[
            ReadPage.model_validate(
                {
                    "number": each.number,
                    "text": each.text,
                    "framing": each.framing,
                    "legibility": each.legibility,
                }
            )
            for each in reader.read.pages
        ],
        model_id=reader.read.model_id,
    )
    deadline = asyncio.get_running_loop().time() + seconds
    return await after_second_look(reader, b"photo", "image/jpeg", answer, deadline=deadline)


@pytest.mark.requirement("SCAN-062")
@pytest.mark.parametrize("framing", ["partial", "clipped"])
async def test_a_page_that_the_second_look_finds_whole_is_answered_as_whole(framing: str) -> None:
    reader = Scripted(pages(page(1, framing)), {"only": WHOLE})

    assert framings(await read(reader)) == ["whole"]


@pytest.mark.requirement("SCAN-062")
@pytest.mark.parametrize("framing", ["partial", "clipped"])
async def test_a_page_that_the_second_look_does_not_find_whole_keeps_its_framing(
    framing: str,
) -> None:
    reader = Scripted(pages(page(1, framing)), {"only": NOT_WHOLE})

    assert framings(await read(reader)) == [framing]


@pytest.mark.requirement("SCAN-062")
@pytest.mark.parametrize(
    "answered",
    [pages(page(1, "whole")), pages(page(1, "whole"), page(2, "whole")), pages()],
    ids=["one page", "two pages", "no page"],
)
async def test_a_photo_without_a_marked_page_asks_for_no_second_look(answered: PagesRead) -> None:
    reader = Scripted(answered)

    _ = await read(reader)

    assert reader.asked == []


@pytest.mark.requirement("SCAN-062")
async def test_the_one_page_of_a_photo_is_asked_as_the_only_one() -> None:
    reader = Scripted(pages(page(1, "clipped")), {"only": WHOLE})

    _ = await read(reader)

    assert reader.asked == ["only"]


@pytest.mark.requirement("SCAN-062")
@pytest.mark.parametrize(
    ("first", "second", "place"),
    [("clipped", "whole", "left"), ("whole", "partial", "right")],
)
async def test_of_two_pages_the_marked_one_is_asked_by_its_place(
    first: str, second: str, place: PagePlace
) -> None:
    reader = Scripted(pages(page(1, first), page(2, second)), {place: WHOLE})

    answer = await read(reader)

    assert reader.asked == [place]
    assert framings(answer) == ["whole", "whole"]


@pytest.mark.requirement("SCAN-062")
@pytest.mark.parametrize(
    ("left", "right", "expected"),
    [(WHOLE, NOT_WHOLE, ["whole", "partial"]), (NOT_WHOLE, WHOLE, ["clipped", "whole"])],
    ids=["left", "right"],
)
async def test_two_marked_pages_are_looked_at_together_and_each_follows_its_answer(
    left: LookedAgain, right: LookedAgain, expected: list[str]
) -> None:
    both = pages(page(1, "clipped"), page(2, "partial"))
    reader = Scripted(both, {"left": left, "right": right}, together=2)

    answer = await read(reader)

    assert reader.asked == ["left", "right"]
    assert framings(answer) == expected


@pytest.mark.requirement("SCAN-062")
def test_four_clear_edges_find_a_page_whole() -> None:
    look = SecondLook(page="only", top="clear", right="clear", bottom="clear", left="clear")

    assert finds_whole(look)


@pytest.mark.requirement("SCAN-062")
@pytest.mark.parametrize(
    ("side", "edge"),
    list(product(("top", "right", "bottom", "left"), ("cuts", "unsure"))),
)
def test_one_edge_that_is_not_clear_keeps_the_mark(side: str, edge: Edge) -> None:
    edges = {"top": "clear", "right": "clear", "bottom": "clear", "left": "clear", side: edge}

    assert not finds_whole(SecondLook.model_validate({"page": "only", **edges}))


@pytest.mark.requirement("SCAN-062")
@pytest.mark.parametrize("place", PLACES)
def test_the_instructions_ask_about_one_page_and_leave_doubt_to_the_mark(
    place: PagePlace,
) -> None:
    asked = second_look_at(place)

    assert f"Give '{place}' as the page." in asked
    about = {
        "only": "the page that the photo is of",
        "left": "the left one of the two facing pages",
        "right": "the right one of the two facing pages",
    }
    assert [other for other, words in about.items() if words in asked] == [place]
    for part in (
        "the end of the paper",
        "lies in the margin close to the text",
        "cuts off the paper, the page number or the running head",
        "An edge is 'unsure' in every other case",
    ):
        assert part in asked
    for word in ("child", "kid"):
        assert word not in asked.lower()


@pytest.mark.requirement("SCAN-063")
async def test_a_second_look_changes_the_framing_and_nothing_else() -> None:
    marked = ReadPage(
        number=4, text=SENTENCE, framing="clipped", legibility="poor", orientation="left"
    )
    other = ReadPage(number=5, text="More.", framing="partial", legibility="partly")
    before = PageReadingResponse(pages=[marked, other], model_id="model-a")
    reader = Scripted(pages(), {"left": WHOLE, "right": NOT_WHOLE})
    deadline = asyncio.get_running_loop().time() + 1.0

    after = await after_second_look(reader, b"photo", "image/jpeg", before, deadline=deadline)

    assert after == PageReadingResponse(
        pages=[marked.model_copy(update={"framing": "whole"}), other], model_id="model-a"
    )
    assert before.pages[0].framing == "clipped"


@pytest.mark.requirement("SCAN-063")
@pytest.mark.parametrize("look", [WHOLE, NOT_WHOLE], ids=["whole", "not whole"])
async def test_a_whole_page_beside_a_marked_one_stays_whole(look: LookedAgain) -> None:
    reader = Scripted(pages(page(1, "whole"), page(2, "clipped")), {"left": look, "right": look})

    answer = await read(reader)

    assert framings(answer)[0] == "whole"
    assert reader.asked == ["right"]


@pytest.mark.requirement("SCAN-064")
@pytest.mark.parametrize(
    ("looks", "event"),
    [
        ({"only": ProviderUnavailable()}, None),
        ({"only": BrokenOutput((ANSWERED,))}, "second_look_outside_format"),
        ({}, "second_look_out_of_time"),
    ],
    ids=["unavailable", "broken", "never"],
)
async def test_a_second_look_without_a_usable_answer_keeps_the_mark(
    looks: dict[PagePlace, Look], event: str | None, caplog: pytest.LogCaptureFixture
) -> None:
    reader = Scripted(pages(page(1, "clipped")), looks)

    with caplog.at_level("DEBUG", logger="dogear_worker"):
        answer = await looked_at(reader, seconds=0.05)

    assert [(each.text, each.framing) for each in answer.pages] == [(SENTENCE, "clipped")]
    lines = [JsonLines().format(record) for record in caplog.records]
    assert len(lines) == (0 if event is None else 1)
    assert all(event is not None and event in line for line in lines)
    assert all(SENTENCE not in line and ANSWERED not in line for line in lines)


@pytest.mark.requirement("SCAN-064")
async def test_one_second_look_that_never_answers_does_not_cost_the_other_page() -> None:
    reader = Scripted(pages(page(1, "clipped"), page(2, "partial")), {"right": WHOLE})

    answer = await looked_at(reader, seconds=0.05)

    assert framings(answer) == ["clipped", "whole"]


@pytest.mark.requirement("SCAN-064")
async def test_a_first_reading_that_used_up_the_time_keeps_the_pages_and_the_mark(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # The reading moves the clock of the loop, so no real time decides the test.
    loop = asyncio.get_running_loop()
    clock = loop.time
    passed: list[float] = []
    monkeypatch.setattr(loop, "time", lambda: clock() + sum(passed))
    reader = Scripted(pages(page(1, "clipped")), on_read=lambda: passed.append(59.99))

    answer = await read(reader, time_limit=60.0)

    assert framings(answer) == ["clipped"]


@pytest.mark.requirement("SCAN-064")
async def test_no_time_left_keeps_the_mark() -> None:
    reader = Scripted(pages(page(1, "clipped")))

    answer = await looked_at(reader, seconds=0.0)

    assert framings(answer) == ["clipped"]


@pytest.mark.requirement("SCAN-064")
async def test_a_second_look_has_its_own_limit_within_the_time_of_a_photo(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert SECOND_LOOK_SECONDS == 10.0 < TIME_LIMIT_SECONDS
    monkeypatch.setattr("dogear_worker.page_reading.SECOND_LOOK_SECONDS", 0.01)
    reader = Scripted(pages(page(1, "clipped")))

    async with asyncio.timeout(1.0):
        answer = await looked_at(reader, seconds=60.0)

    assert framings(answer) == ["clipped"]


class WithoutSecondLook(PageReader):
    @override
    async def read_pages(
        self, content: bytes, media_type: str, language: str, broken: Sequence[str]
    ) -> PagesRead | BrokenOutput | ProviderUnavailable:
        return pages(page(1, "clipped"))


@pytest.mark.requirement("SCAN-064")
async def test_a_page_reader_without_a_second_look_keeps_the_mark() -> None:
    assert framings(await read(WithoutSecondLook())) == ["clipped"]
