"""Each module of the domain and of the application is a capability or is shared.

The capabilities of a package do not import each other: an independence
contract of the root ``pyproject.toml`` names them. A module that is in
neither list would be left out of that contract unnoticed.
"""

import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[3]
# The modules that every capability of their package may import.
SHARED = {
    "dogear_domain": frozenset({"identifiers", "language", "photo", "rejection", "skills"}),
    "dogear_application": frozenset({"passages", "ports", "quiz", "retries"}),
}
CONTRACTS = {
    "dogear_domain": "Capabilities of the domain do not import each other",
    "dogear_application": "Capabilities of the application do not import each other",
}
SOURCES = {
    "dogear_domain": ROOT / "server/domain/src/dogear_domain",
    "dogear_application": ROOT / "server/application/src/dogear_application",
}


def modules_of(package: str) -> set[str]:
    return {
        path.stem
        for path in SOURCES[package].iterdir()
        if path.stem != "__init__" and (path.suffix == ".py" or (path / "__init__.py").is_file())
    }


@pytest.mark.parametrize("package", sorted(SOURCES))
def test_every_module_is_a_capability_of_the_contract_or_is_shared(package: str) -> None:
    capabilities = sorted(modules_of(package) - SHARED[package])
    contract = {
        "name": CONTRACTS[package],
        "type": "independence",
        "modules": [f"{package}.{capability}" for capability in capabilities],
    }
    configuration = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))

    assert capabilities
    assert contract in configuration["tool"]["importlinter"]["contracts"], (
        f"name each capability of {package} in its independence contract of pyproject.toml,"
        " or name a module that every capability may import in SHARED"
    )


@pytest.mark.parametrize("package", sorted(SOURCES))
def test_every_shared_module_exists(package: str) -> None:
    assert SHARED[package] <= modules_of(package)
