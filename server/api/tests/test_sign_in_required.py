"""Every operation for which the HTTP contract requires a sign-in refuses a request without one."""

import re
from http import HTTPMethod
from importlib.resources import files

import httpx
import pytest
from pydantic import BaseModel

from dogear_api import models

# `make generate` writes this copy of `api/openapi.yaml`, and `make types` fails when it is stale.
CONTRACT = files("dogear_api.server") / "_generated" / "openapi.json"
PATH_PARAMETER = re.compile(r"\{[^}]+\}")
# Every path parameter of the contract is an identifier.
IDENTIFIER = "018f4e9b-1a2b-7c3d-9e4f-5a6b7c8d9e0f"

type Security = list[dict[str, list[str]]]


class Operation(BaseModel):
    security: Security | None = None


class Contract(BaseModel):
    security: Security
    paths: dict[str, dict[str, object]]


def operations_that_require_a_sign_in() -> list[tuple[str, str]]:
    """Return the method and the path of each such operation.

    An operation requires what the contract requires of every operation, unless
    it states a requirement of its own. An empty requirement asks for nothing.
    """
    contract = Contract.model_validate_json(CONTRACT.read_bytes())
    found: list[tuple[str, str]] = []
    for path, item in contract.paths.items():
        for method, definition in item.items():
            if method.upper() not in HTTPMethod.__members__:
                continue
            own = Operation.model_validate(definition).security
            required = contract.security if own is None else own
            if required and all(required):
                found.append((method.upper(), PATH_PARAMETER.sub(IDENTIFIER, path)))
    return found


@pytest.mark.requirement("API-001")
async def test_a_request_without_a_sign_in_is_refused_with_a_code(
    client: httpx.AsyncClient,
) -> None:
    operations = operations_that_require_a_sign_in()

    answers = {(method, path): await client.request(method, path) for method, path in operations}

    assert operations, "the contract requires a sign-in for no operation"
    assert {
        operation: (response.status_code, models.Problem.model_validate_json(response.content).code)
        for operation, response in answers.items()
    } == dict.fromkeys(operations, (httpx.codes.UNAUTHORIZED, "not_signed_in"))
