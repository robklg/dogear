import logging
from contextlib import AbstractAsyncContextManager
from dataclasses import replace
from typing import override
from uuid import UUID

import httpx
import pytest

from dogear_api import models
from dogear_api.composition import Wiring, build_app
from dogear_application.ports import Database, UnitOfWork
from dogear_logs.lines import JsonLines, line_of

LOGGER = "dogear_logs.requests"
NAME = "Bookworm"
# What a person typed to sign in.
ENTERED = "open sesame"
SESSION = UUID(int=201)
INTERNAL_SERVER_ERROR = 500


class UnreachableDatabase(Database):
    """Raises as a library does: with a message that quotes what it failed on."""

    @override
    def begin(self) -> AbstractAsyncContextManager[UnitOfWork]:
        raise ConnectionError(f"no connection for {NAME} with {ENTERED}")

    @override
    async def reachable(self) -> bool:
        return False


def request_records(caplog: pytest.LogCaptureFixture) -> list[logging.LogRecord]:
    return [record for record in caplog.records if record.name == LOGGER]


@pytest.mark.requirement("API-002")
async def test_a_fault_in_an_endpoint_is_answered_with_a_code_of_the_http_contract(
    wiring: Wiring, caplog: pytest.LogCaptureFixture
) -> None:
    app = build_app(replace(wiring, database=UnreachableDatabase()))
    transport = httpx.ASGITransport(app=app)

    async with httpx.AsyncClient(transport=transport, base_url="https://dogear.test/api") as client:
        response = await client.post("/sign-in", json={"name": NAME, "password": ENTERED})

    assert response.status_code == INTERNAL_SERVER_ERROR
    assert models.Fault.model_validate(response.json()).code == "internal_error"
    (record,) = request_records(caplog)
    line = line_of(record)
    assert line["event"] == "request_failed"
    assert line["level"] == "error"
    assert line["route"] == "/api/sign-in"
    assert line["request_id"] == UUID(response.headers["x-request-id"])
    assert [record for record in caplog.records if record.levelno >= logging.ERROR] == [record]


@pytest.mark.requirement("PRIV-003")
async def test_the_line_of_a_fault_holds_nothing_that_the_request_held(
    wiring: Wiring, caplog: pytest.LogCaptureFixture
) -> None:
    app = build_app(replace(wiring, database=UnreachableDatabase()))
    transport = httpx.ASGITransport(app=app)

    async with httpx.AsyncClient(transport=transport, base_url="https://dogear.test/api") as client:
        _ = await client.post("/sign-in", json={"name": NAME, "password": ENTERED})

    (record,) = request_records(caplog)
    text = JsonLines().format(record)
    assert "ConnectionError" in text
    assert NAME not in text
    assert ENTERED not in text


@pytest.mark.requirement("LOG-001")
async def test_a_request_leaves_a_line_with_its_route_and_its_status(
    client: httpx.AsyncClient, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.INFO):
        response = await client.get(f"/reading-sessions/{SESSION}")

    assert response.status_code == httpx.codes.UNAUTHORIZED
    (record,) = request_records(caplog)
    line = line_of(record)
    assert line["event"] == "request"
    assert line["method"] == "GET"
    assert line["route"] == "/api/reading-sessions/{readingSessionId}"
    assert line["status"] == httpx.codes.UNAUTHORIZED
    assert line["request_id"] == UUID(response.headers["x-request-id"])
