"""The core server, wired to in-memory fakes at every port, behind an HTTP client."""

from collections.abc import AsyncGenerator
from datetime import UTC, datetime

import httpx
import pytest

from dogear_adapters.fakes import (
    FixedClock,
    MemoryDatabase,
    PlainHasher,
    ScriptedAssessor,
    ScriptedCatalogue,
    ScriptedHardWordFinder,
    ScriptedPageBreakChecker,
    ScriptedPageReader,
    ScriptedRecogniser,
    ScriptedReteller,
    ScriptedStoryNoteWriter,
    ScriptedUnderlineFinder,
    SequentialIdentifiers,
    SequentialTokens,
)
from dogear_api.composition import Wiring, build_app

NOW = datetime(2026, 3, 14, 17, 0, tzinfo=UTC)


@pytest.fixture
def catalogue() -> ScriptedCatalogue:
    return ScriptedCatalogue()


@pytest.fixture
def recogniser() -> ScriptedRecogniser:
    return ScriptedRecogniser()


@pytest.fixture
def page_reader() -> ScriptedPageReader:
    return ScriptedPageReader()


@pytest.fixture
def page_break_checker() -> ScriptedPageBreakChecker:
    return ScriptedPageBreakChecker()


@pytest.fixture
def reteller() -> ScriptedReteller:
    return ScriptedReteller()


@pytest.fixture
def wiring(
    reteller: ScriptedReteller,
    catalogue: ScriptedCatalogue,
    recogniser: ScriptedRecogniser,
    page_reader: ScriptedPageReader,
    page_break_checker: ScriptedPageBreakChecker,
) -> Wiring:
    return Wiring(
        database=MemoryDatabase(),
        assessor=ScriptedAssessor(),
        recogniser=recogniser,
        page_reader=page_reader,
        page_break_checker=page_break_checker,
        story_note_writer=ScriptedStoryNoteWriter(),
        reteller=reteller,
        hard_word_finder=ScriptedHardWordFinder(),
        underline_finder=ScriptedUnderlineFinder(),
        catalogue=catalogue,
        hasher=PlainHasher(),
        tokens=SequentialTokens(),
        identifiers=SequentialIdentifiers(),
        clock=FixedClock(NOW),
    )


@pytest.fixture
async def client(wiring: Wiring) -> AsyncGenerator[httpx.AsyncClient]:
    transport = httpx.ASGITransport(app=build_app(wiring))
    async with httpx.AsyncClient(transport=transport, base_url="https://dogear.test/api") as client:
        yield client


@pytest.fixture
async def reader(wiring: Wiring, client: httpx.AsyncClient) -> httpx.AsyncClient:
    """A client on which a reader is signed in."""
    _ = await wiring.accounts.create("Bookworm", "reader", "open sesame")
    response = await client.post("/sign-in", json={"name": "Bookworm", "password": "open sesame"})
    assert response.status_code == httpx.codes.OK
    return client
