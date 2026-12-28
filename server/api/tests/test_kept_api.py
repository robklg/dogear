"""What the HTTP interface tells of kept photos: the number of days, and nothing kept."""

import base64
import logging
from dataclasses import replace
from pathlib import Path

import httpx
import pytest

from dogear_adapters.fakes import MemoryDatabase, ScriptedRawAnswerModels
from dogear_api.composition import Keeping, Wiring, build_app
from dogear_application.kept import RetentionPeriod
from dogear_application.ports import RawAnswer, ReadPages
from dogear_domain.reading import ReadPage
from dogear_logs.lines import JsonLines

SESSION = "/reading-sessions/018f4e9b-1a2b-7c3d-9e4f-5a6b7c8d9e0f"
SCAN = SESSION + "/scans/018f4e9d-3c4d-7e5f-9a6b-7c8d9e0f1a2b"
PHOTO = b"\xff\xd8\xff-the-bytes-of-a-kept-photo"
ENCODED = base64.b64encode(PHOTO).decode()
WRITTEN = "what-the-model-wrote"
CONTRACT = Path(__file__).parents[3] / "api" / "openapi.yaml"
READ = ReadPages(
    pages=[ReadPage(number=12, text="A fox sees a crow.", framing="whole", legibility="clear")],
    model="a-model",
)


def raw() -> RawAnswer:
    return RawAnswer(WRITTEN, "end_turn", "a-model", "a-version")


@pytest.fixture
def wiring(wiring: Wiring) -> Wiring:
    models = ScriptedRawAnswerModels(pages=READ, page_answers=[raw()], assessment_answers=[raw()])
    return replace(wiring, keeping=Keeping(RetentionPeriod(7), models))


async def signed_in(wiring: Wiring, client: httpx.AsyncClient, role: str) -> httpx.Response:
    _ = await wiring.accounts.create(
        role, "parent" if role == "Parent" else "reader", "open sesame"
    )
    return await client.post("/sign-in", json={"name": role, "password": "open sesame"})


@pytest.mark.requirement("SCREEN-094")
async def test_each_answer_about_an_account_names_the_days(
    wiring: Wiring, client: httpx.AsyncClient
) -> None:
    signed = await signed_in(wiring, client, "Parent")
    account = await client.get("/account")
    household = await client.get("/accounts")
    goals = await client.put("/account/goals", json={"goals": ["vocabulary"]})

    assert signed.json()["photosKeptDays"] == 7
    assert account.json()["photosKeptDays"] == 7
    assert household.json()["accounts"] == [account.json()]
    assert goals.json()["photosKeptDays"] == 7


@pytest.mark.requirement("SCREEN-094")
async def test_without_a_period_no_answer_names_days(wiring: Wiring) -> None:
    wiring = replace(wiring, keeping=None)
    transport = httpx.ASGITransport(app=build_app(wiring))
    async with httpx.AsyncClient(transport=transport, base_url="https://dogear.test/api") as plain:
        signed = await signed_in(wiring, plain, "Parent")
        account = await plain.get("/account")
        household = await plain.get("/accounts")

    assert "photosKeptDays" not in signed.json()
    assert "photosKeptDays" not in account.json()
    assert "photosKeptDays" not in household.json()["accounts"][0]


@pytest.mark.requirement("PRIV-009", "PRIV-003")
async def test_no_answer_and_no_log_line_holds_a_kept_photo_or_a_raw_answer(
    wiring: Wiring, reader: httpx.AsyncClient, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    added = await reader.post("/books", json={"title": "Three Owls", "language": "en"})
    start = {"bookId": added.json()["id"], "startedAt": "2026-03-14T16:00:00Z"}
    answers = [await reader.put(SESSION, json=start)]
    stop = {"stoppedAt": "2026-03-14T16:20:00Z"}
    answers.append(await reader.put(f"{SESSION}/stop", json=stop))
    photo = {"photo": ENCODED, "mediaType": "image/jpeg", "takenAt": "2026-03-14T16:21:00Z"}
    answers.append(await reader.put(SCAN, json=photo))
    summary = {"text": "A fox waits.", "writtenAt": "2026-03-14T16:25:00Z"}
    answers.append(await reader.put(f"{SESSION}/summary", json=summary))
    _ = await reader.put(f"{SESSION}/assessment-request", json={"language": "en"})
    assert await wiring.assessment.assess_next()
    answers.append(await reader.get(SESSION))
    answers.append(await reader.get("/account"))
    assert isinstance(wiring.database, MemoryDatabase)
    assert wiring.database.state.kept_photos
    assert {each.kind for each in wiring.database.state.raw_answers.values()} == {
        "page_reading",
        "assessment",
    }

    for answer in answers:
        assert answer.status_code == httpx.codes.OK
        for kept in (WRITTEN.encode(), b"the-bytes-of-a-kept-photo", ENCODED.encode()):
            assert kept not in answer.content
    lines = "\n".join(JsonLines().format(record) for record in caplog.records)
    assert WRITTEN not in lines
    assert ENCODED not in lines
    assert "the-bytes-of-a-kept-photo" not in lines


@pytest.mark.requirement("PRIV-009")
def test_no_operation_of_the_contract_names_a_kept_photo_or_a_raw_answer() -> None:
    paths = CONTRACT.read_text("utf-8").partition("\npaths:\n")[2].partition("\ncomponents:")[0]

    assert paths
    assert "kept" not in paths.lower()
    assert "raw-answer" not in paths.lower()
