"""The core server answers every operation as api/openapi.yaml describes it."""

# Schemathesis publishes incomplete types. These rules are off in this file only.
# pyright: reportUnknownMemberType=false, reportUnknownParameterType=false
# pyright: reportUntypedFunctionDecorator=false, reportMissingTypeArgument=false

from pathlib import Path

import schemathesis
from schemathesis import Case

from dogear_api.composition import create_app

CONTRACT = Path(__file__).parents[4] / "api" / "openapi.yaml"

schema = schemathesis.openapi.from_path(CONTRACT)
schema.app = create_app()


@schema.parametrize()
def test_response_conforms_to_the_contract(case: Case) -> None:
    # Given any request that the contract allows
    # When the core server answers it
    # Then the answer has a status, headers and a body that the contract declares
    _ = case.call_and_validate()
