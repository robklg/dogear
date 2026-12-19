"""The running core server keeps the HTTP contract.

Schemathesis derives requests from ``api/openapi.yaml`` and checks every
answer against it. The core server runs on PostgreSQL; the assessment worker
is a fake.
"""
# Schemathesis publishes incomplete types. These rules are off in this file only.
# pyright: reportUnknownMemberType=false, reportUnknownParameterType=false
# pyright: reportUntypedFunctionDecorator=false, reportMissingTypeArgument=false
# pyright: reportUnknownVariableType=false

import asyncio
from datetime import UTC, datetime
from pathlib import Path

import pytest
import schemathesis
from fastapi import FastAPI
from schemathesis.checks import positive_data_acceptance

from dogear_adapters.fakes import PlainHasher, ScriptedAssessor
from dogear_adapters.postgres.storage import PostgresDatabase, create_engine
from dogear_adapters.system import SecretTokens, SystemClock, TimeOrderedIdentifiers
from dogear_api.composition import Wiring, build_app
from dogear_application.accounts import SignedIn

CONTRACT = Path(__file__).parents[4] / "api" / "openapi.yaml"
STARTED = datetime(2026, 3, 14, 16, 0, tzinfo=UTC)

schema = schemathesis.pytest.from_fixture("contract")


@pytest.fixture(scope="session")
def wiring(database_url: str) -> Wiring:
    # Without a pool, no connection outlives the event loop of one request.
    return Wiring(
        database=PostgresDatabase(create_engine(database_url, pooled=False)),
        assessor=ScriptedAssessor(),
        hasher=PlainHasher(),
        tokens=SecretTokens(),
        identifiers=TimeOrderedIdentifiers(),
        clock=SystemClock(),
    )


@pytest.fixture(scope="session")
def app(wiring: Wiring) -> FastAPI:
    return build_app(wiring)


@pytest.fixture(scope="session")
def sign_in(wiring: Wiring) -> str:
    """The token of a reader who is signed in and has a book."""

    async def prepare() -> str:
        _ = await wiring.accounts.create("Bookworm", "reader", "open sesame")
        _ = await wiring.books.add("The Fox and the Crow", "en", 48)
        signed_in = await wiring.accounts.sign_in("Bookworm", "open sesame")
        assert isinstance(signed_in, SignedIn)
        return signed_in.token

    return asyncio.run(prepare())


@pytest.fixture(scope="session")
def contract(app: FastAPI) -> schemathesis.BaseSchema:
    loaded = schemathesis.openapi.from_path(CONTRACT)
    loaded.app = app
    return loaded


@schema.parametrize()
def test_the_core_server_keeps_the_http_contract(case: schemathesis.Case, sign_in: str) -> None:
    # The bounds of a title or a summary live in the domain, so the core server
    # refuses some requests that are valid by the contract. It answers them with
    # 422 and a code; Schemathesis expects valid data to be accepted.
    _ = case.call_and_validate(
        cookies={"dogear_sign_in": sign_in},
        excluded_checks=[positive_data_acceptance],
    )
