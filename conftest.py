"""Test rules that hold for every test in the repository.

Goal: a test is hermetic, and its level follows from where it lives. A test
under a ``contract`` directory is a contract test; every other test is a
unit test and runs without network access.
"""

import pytest
from beartype.claw import beartype_packages
from hypothesis import settings
from pytest_socket import disable_socket, enable_socket

# Property tests keep no examples between runs and share none between workers.
settings.register_profile("hermetic", database=None, deadline=None)
settings.load_profile("hermetic")

# Check the type annotations of hand-written code at run time, during tests.
beartype_packages(
    (
        "dogear_adapters",
        "dogear_api.background",
        "dogear_api.cli",
        "dogear_api.composition",
        "dogear_api.services",
        "dogear_application",
        "dogear_derived",
        "dogear_domain",
        "dogear_logs",
        "dogear_worker",
        "dogear_worker_contract",
    )
)


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    for item in items:
        level = "contract" if "contract" in item.path.parts else "unit"
        item.add_marker(level)


def pytest_runtest_setup(item: pytest.Item) -> None:
    if item.get_closest_marker("unit") is not None:
        disable_socket(allow_unix_socket=True)


def pytest_runtest_teardown(item: pytest.Item) -> None:
    if item.get_closest_marker("unit") is not None:
        enable_socket()
