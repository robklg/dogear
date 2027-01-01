# SPDX-License-Identifier: GPL-3.0-or-later
"""The setup of deploy/server/ agrees with the app, and the guide with both."""

from __future__ import annotations

import re

import pytest

from tools.tests.test_deploy import documents, field, is_mapping, items
from tools.tests.test_repository_agreement import read

COMPOSE = "deploy/server/compose.yaml"
GUIDE = "deploy/README.md"
SETTING = re.compile(r'(?m)^[A-Z_]+_VARIABLE = "([A-Z_]+)"$')
READERS = {
    "core-server": "server/api/src/dogear_api/composition.py",
    "worker": "server/worker/src/dogear_worker/app.py",
}
# The setup decides these itself. It serves HTTPS, so the sign-in cookie stays secure.
NOT_FOR_A_PERSON = {"DOGEAR_WORKER_URL", "DOGEAR_INSECURE_COOKIE"}


def services() -> dict[str, object]:
    found = field(documents(read(COMPOSE))[0], "services")
    assert is_mapping(found)
    return found


def settings(component: str) -> set[str]:
    return set(SETTING.findall(read(READERS[component]))) - NOT_FOR_A_PERSON


@pytest.mark.requirement("DEPLOY-003")
def test_the_worker_shares_a_network_with_the_core_server_only() -> None:
    found = services()
    networks = items(field(found["worker"], "networks"))
    assert networks
    beside = {
        name
        for name, service in found.items()
        if any(network in networks for network in items(field(service, "networks")))
    }
    assert beside == {"worker", "core-server"}


def test_only_the_proxy_publishes_a_port() -> None:
    assert [name for name, service in services().items() if field(service, "ports")] == ["proxy"]


@pytest.mark.requirement("DEPLOY-002")
def test_the_core_server_starts_after_the_migrations() -> None:
    condition = field(services()["core-server"], "depends_on", "migrate", "condition")
    assert condition == "service_completed_successfully"


@pytest.mark.parametrize("component", READERS)
def test_a_person_can_set_what_a_component_reads_and_finds_it_in_the_guide(component: str) -> None:
    expected = settings(component)
    assert expected
    environment = field(services()[component], "environment")
    assert is_mapping(environment)
    assert expected - set(environment) == set()
    assert expected - set(re.findall(r"`([A-Z_]+)[`=]", read(GUIDE))) == set()
