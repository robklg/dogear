import asyncio
from contextlib import AbstractAsyncContextManager
from dataclasses import replace
from typing import override

import httpx
import pytest

from dogear_api import models
from dogear_api.background import BackgroundWork
from dogear_api.composition import Wiring, build_app
from dogear_application.ports import Database, UnitOfWork


class SilentDatabase(Database):
    """A database that gives no answer."""

    @override
    def begin(self) -> AbstractAsyncContextManager[UnitOfWork]:
        raise ConnectionError

    @override
    async def reachable(self) -> bool:
        return False


async def ask(
    wiring: Wiring, path: str, background: BackgroundWork | None = None
) -> httpx.Response:
    transport = httpx.ASGITransport(app=build_app(wiring, background=background))
    async with httpx.AsyncClient(transport=transport, base_url="https://dogear.test/api") as client:
        return await client.get(path)


async def nothing() -> None:
    """Background work that ends at once."""


def unavailable(response: httpx.Response) -> str:
    assert response.status_code == httpx.codes.SERVICE_UNAVAILABLE
    return models.Unavailable.model_validate_json(response.content).code


@pytest.mark.parametrize("path", ["/health", "/readiness"])
async def test_a_core_server_that_works_says_so(wiring: Wiring, path: str) -> None:
    response = await ask(wiring, path)

    assert response.status_code == httpx.codes.OK
    assert models.Health.model_validate_json(response.content).status == "ok"


@pytest.mark.requirement("SYS-001")
async def test_the_core_server_is_not_ready_while_its_database_gives_no_answer(
    wiring: Wiring,
) -> None:
    silent = replace(wiring, database=SilentDatabase())

    assert unavailable(await ask(silent, "/readiness")) == "database_unreachable"


async def test_a_core_server_without_its_database_still_works(wiring: Wiring) -> None:
    response = await ask(replace(wiring, database=SilentDatabase()), "/health")

    assert response.status_code == httpx.codes.OK


@pytest.mark.requirement("SYS-002")
async def test_the_core_server_does_not_work_once_its_background_work_has_ended(
    wiring: Wiring,
) -> None:
    background = BackgroundWork()
    background.task = asyncio.create_task(nothing())
    await background.task

    assert unavailable(await ask(wiring, "/health", background)) == "background_work_stopped"


async def test_the_core_server_works_while_its_background_work_runs(wiring: Wiring) -> None:
    background = BackgroundWork()
    background.task = asyncio.create_task(asyncio.sleep(60))

    response = await ask(wiring, "/health", background)
    _ = background.task.cancel()

    assert response.status_code == httpx.codes.OK
