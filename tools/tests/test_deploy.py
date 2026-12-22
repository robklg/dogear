# SPDX-License-Identifier: GPL-3.0-or-later
"""The manifests of deploy/ describe the app and nothing of an instance.

Each checker returns the problems it finds. A test runs it on the files of
the repository, which have none, and on a small input that breaks its rule.
The requirement markers are the ones that pytest reads, so this file needs
pytest.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import TypeGuard

import pytest
import yaml

from tools.tests.test_repository_agreement import ROOT, one, read

DEPLOY = "deploy"
KUSTOMIZATION = "kustomization.yaml"
WORKFLOW = ".github/workflows/checks.yml"
SETTINGS = "dogear-settings"
GOOGLE_BOOKS = "google-books"
DATABASE_APP = "database-app"
DATABASE_KEYS = {"host", "port", "dbname", "username", "password"}
DATABASE_URL = "DOGEAR_DATABASE_URL"
MIGRATION = ["python", "-m", "dogear_adapters.postgres.migrate"]
NAME_LABEL = "app.kubernetes.io/name"

# What an instance decides: where it runs, how much it may use, its settings
# and its secrets.
INSTANCE_KINDS = {"Secret", "ConfigMap", "Ingress", "Namespace", "ResourceQuota", "LimitRange"}
INSTANCE_KEYS = {"namespace", "host", "hosts", "resources", "images"}
SECRET_WORDS = ("PASSWORD", "SECRET", "TOKEN", "KEY")
# The jobs of the workflow that no deployment waits for.
NOT_A_CHECK = {"publish", "review-flags"}


# --- Reading YAML ----------------------------------------------------------------


def documents(text: str) -> list[object]:
    return list(yaml.safe_load_all(text))


def is_mapping(value: object) -> TypeGuard[dict[str, object]]:
    return isinstance(value, dict)


def is_sequence(value: object) -> TypeGuard[list[object]]:
    return isinstance(value, list)


def field(value: object, *keys: str) -> object:
    """Return the value under a path of keys, or None where the path ends."""
    for key in keys:
        if not is_mapping(value):
            return None
        value = value.get(key)
    return value


def items(value: object) -> list[object]:
    return value if is_sequence(value) else []


def text(value: object) -> str:
    return value if isinstance(value, str) else ""


def labels(value: object) -> dict[str, object]:
    return value if is_mapping(value) else {}


def walk(value: object) -> Iterator[tuple[str, object]]:
    """Yield each key of every mapping in a document, with its value."""
    if is_mapping(value):
        for key, child in value.items():
            yield key, child
            yield from walk(child)
    elif is_sequence(value):
        for child in value:
            yield from walk(child)


def manifests() -> list[object]:
    """The kustomization of deploy/ and the documents of each of its resources."""
    kustomization = documents(read(f"{DEPLOY}/{KUSTOMIZATION}"))
    found = list(kustomization)
    for resource in items(field(kustomization[0], "resources")):
        found.extend(documents(read(f"{DEPLOY}/{text(resource)}")))
    return found


# --- The parts of a Deployment ------------------------------------------------------


def deployments(docs: list[object]) -> dict[str, object]:
    return {
        text(field(doc, "metadata", "name")): doc
        for doc in docs
        if field(doc, "kind") == "Deployment"
    }


def pod_containers(deployment: object, kind: str = "containers") -> list[object]:
    return items(field(deployment, "spec", "template", "spec", kind))


def every_container(deployment: object) -> list[object]:
    return pod_containers(deployment, "initContainers") + pod_containers(deployment)


def main_container(deployment: object) -> object:
    containers = pod_containers(deployment)
    return containers[0] if containers else None


def pod_labels(deployment: object) -> dict[str, object]:
    return labels(field(deployment, "spec", "template", "metadata", "labels"))


def env(container: object) -> dict[str, object]:
    return {text(field(entry, "name")): entry for entry in items(field(container, "env"))}


def selects(selector: object, pod: dict[str, object]) -> bool:
    wanted = labels(field(selector, "matchLabels"))
    return bool(wanted) and all(pod.get(key) == value for key, value in wanted.items())


# --- Checkers -------------------------------------------------------------------


def instance_details(docs: list[object]) -> list[str]:
    problems: list[str] = []
    for doc in docs:
        kind = text(field(doc, "kind"))
        if kind in INSTANCE_KINDS:
            problems.append(f"a {kind} belongs to an instance")
        # The resources of a Kustomization are files, not the resources of a container.
        files = "resources" if kind == "Kustomization" else ""
        scanned = {key: value for key, value in labels(doc).items() if key != files}
        for key, value in walk(scanned):
            if key in INSTANCE_KEYS:
                problems.append(f"the key {key} belongs to an instance")
            if key == "image" and any(mark in text(value) for mark in "/:@"):
                problems.append(f"the image {text(value)} names a registry or a tag")
            if key == "env":
                for entry in items(value):
                    name = text(field(entry, "name"))
                    secret = field(entry, "valueFrom", "secretKeyRef")
                    if any(word in name for word in SECRET_WORDS) and secret is None:
                        problems.append(f"{name} does not come from a Secret")
    return problems


def migration_problems(docs: list[object]) -> list[str]:
    server = deployments(docs).get("core-server")
    container = main_container(server)
    server_env = env(container)
    if DATABASE_URL not in server_env:
        return [f"the core server reads no {DATABASE_URL}"]
    database = {
        name: entry
        for name, entry in server_env.items()
        if name == DATABASE_URL or name.startswith("DATABASE_")
    }
    for init in pod_containers(server, "initContainers"):
        if field(init, "command") != MIGRATION:
            continue
        if field(init, "image") != field(container, "image"):
            return ["the migrations run in another image than the core server"]
        init_env = env(init)
        missing = [name for name, entry in database.items() if init_env.get(name) != entry]
        if missing:
            return [f"the migrations read another {', '.join(sorted(missing))}"]
        return []
    return ["no init container of the core server applies the migrations"]


def worker_isolation(docs: list[object]) -> list[str]:
    found = deployments(docs)
    worker = pod_labels(found.get("worker"))
    server = pod_labels(found.get("core-server"))
    policies = [
        doc
        for doc in docs
        if field(doc, "kind") == "NetworkPolicy"
        and selects(field(doc, "spec", "podSelector"), worker)
    ]
    if not policies:
        return ["no NetworkPolicy selects the worker"]
    problems: list[str] = []
    for policy in policies:
        if "Ingress" not in items(field(policy, "spec", "policyTypes")):
            problems.append("a policy of the worker does not limit ingress")
        for rule in items(field(policy, "spec", "ingress")):
            peers = items(field(rule, "from"))
            if not peers:
                problems.append("a rule of the worker admits every source")
            problems.extend(
                "a rule of the worker admits more than the core server"
                for peer in peers
                if set(labels(peer)) != {"podSelector"}
                or not selects(field(peer, "podSelector"), server)
            )
    return problems


def publish_problems(workflow: object) -> list[str]:
    jobs = labels(field(workflow, "jobs"))
    publish = jobs.get("publish")
    if publish is None:
        return ["no job publishes"]
    problems: list[str] = []
    condition = text(field(publish, "if"))
    if "github.event_name == 'push'" not in condition or "refs/heads/main" not in condition:
        problems.append("publish runs on more than a push of the main branch")
    checks = sorted(set(jobs) - NOT_A_CHECK)
    if sorted(text(need) for need in items(field(publish, "needs"))) != checks:
        problems.append(f"publish waits for other jobs than {', '.join(checks)}")
    # GitHub cancels a waiting job of a group when another one arrives, whichever commit is newer.
    if field(publish, "concurrency") is not None:
        problems.append("a waiting publish job can be cancelled")
    if field(publish, "environment") != "production":
        problems.append("publish uses no environment production")
    writers = sorted(
        name for name, job in jobs.items() if field(job, "permissions", "packages") == "write"
    )
    if writers != ["publish"] or field(workflow, "permissions", "packages") is not None:
        problems.append("a job other than publish may write packages")
    for step in items(field(publish, "steps")):
        names_deploy = "DEPLOY" in str(field(step, "with")) + text(field(step, "run"))
        if names_deploy and "vars.DEPLOY_REPOSITORY" not in text(field(step, "if")):
            problems.append(
                f"the step {text(field(step, 'name'))} runs without a deploy repository"
            )
    return problems


# --- Tests of the repository ---------------------------------------------------------


@pytest.mark.requirement("DEPLOY-001")
def test_the_manifests_hold_nothing_of_an_instance() -> None:
    assert instance_details(manifests()) == []


@pytest.mark.requirement("DEPLOY-002")
def test_a_pod_of_the_core_server_applies_the_migrations_first() -> None:
    assert migration_problems(manifests()) == []


@pytest.mark.requirement("DEPLOY-003")
def test_the_worker_admits_the_core_server_only() -> None:
    assert worker_isolation(manifests()) == []


@pytest.mark.requirement("DEPLOY-004")
def test_ci_publishes_a_commit_of_main_after_every_check() -> None:
    assert publish_problems(documents(read(WORKFLOW))[0]) == []


@pytest.mark.requirement("SYS-001")
@pytest.mark.requirement("SYS-002")
def test_the_probes_ask_the_core_server_for_its_readiness_and_its_health() -> None:
    contract = documents(read("api/openapi.yaml"))[0]
    prefix = text(field(items(field(contract, "servers"))[0], "url"))
    paths = labels(field(contract, "paths"))
    server = main_container(deployments(manifests()).get("core-server"))
    for probe, path in (("readinessProbe", "/readiness"), ("livenessProbe", "/health")):
        assert path in paths
        assert field(server, probe, "httpGet", "path") == prefix + path


def test_the_app_reads_the_settings_and_the_database_of_its_instance() -> None:
    found = deployments(manifests())
    for name in ("core-server", "worker"):
        sources = items(field(main_container(found.get(name)), "envFrom"))
        assert [field(source, "configMapRef", "name") for source in sources] == [SETTINGS]
    server = found.get("core-server")
    main = main_container(server)
    for container in every_container(server):
        secrets = [
            field(entry, "valueFrom", "secretKeyRef")
            for entry in env(container).values()
            if field(entry, "valueFrom", "secretKeyRef") is not None
        ]
        # The key of the fallback catalogue is optional, and the database is not.
        optional = [secret for secret in secrets if text(field(secret, "name")) == GOOGLE_BOOKS]
        rest = [secret for secret in secrets if secret not in optional]
        assert {text(field(secret, "name")) for secret in rest} == {DATABASE_APP}
        assert {text(field(secret, "key")) for secret in rest} == DATABASE_KEYS
        if container is not main:
            assert optional == []
            continue
        assert [field(secret, "key") for secret in optional] in ([], ["api-key"])
        assert all(field(secret, "optional") is True for secret in optional)
        names = [
            name
            for name, entry in env(container).items()
            if field(entry, "valueFrom", "secretKeyRef", "name") == GOOGLE_BOOKS
        ]
        assert names in ([], ["GOOGLE_BOOKS_API_KEY"])


def test_each_image_is_one_that_make_build_tags() -> None:
    targets = one(r"(?m)^IMAGES := (.+)$", read("Makefile")).split()
    used = {
        text(field(container, "image"))
        for deployment in deployments(manifests()).values()
        for container in every_container(deployment)
    }
    assert used == {f"dogear-{target}" for target in targets}


def test_the_kustomization_names_every_manifest_of_deploy() -> None:
    kustomization = documents(read(f"{DEPLOY}/{KUSTOMIZATION}"))[0]
    files = sorted(
        path.name for path in (ROOT / DEPLOY).glob("*.yaml") if path.name != KUSTOMIZATION
    )
    assert sorted(text(name) for name in items(field(kustomization, "resources"))) == files


def test_every_container_runs_without_rights_on_a_read_only_file_system() -> None:
    for name, deployment in deployments(manifests()).items():
        pod = field(deployment, "spec", "template", "spec")
        assert field(pod, "securityContext", "runAsNonRoot") is True, name
        assert field(pod, "securityContext", "seccompProfile", "type") == "RuntimeDefault", name
        assert field(pod, "automountServiceAccountToken") is False, name
        for container in every_container(deployment):
            context = field(container, "securityContext")
            assert field(context, "allowPrivilegeEscalation") is False, name
            assert field(context, "readOnlyRootFilesystem") is True, name
            assert field(context, "capabilities", "drop") == ["ALL"], name


# --- Tests of the checkers ------------------------------------------------------------

SERVER = """
kind: Deployment
metadata: {name: core-server}
spec:
  template:
    metadata: {labels: {app.kubernetes.io/name: core-server}}
    spec:
      initContainers:
        - name: migrate
          image: {init_image}
          command: [python, -m, dogear_adapters.postgres.migrate]
          env:
            - {name: DOGEAR_DATABASE_URL, value: {init_url}}
      containers:
        - name: core-server
          image: dogear-core-server
          env:
            - {name: DOGEAR_DATABASE_URL, value: postgresql+psycopg://database}
"""
WORKER = """
kind: Deployment
metadata: {name: worker}
spec:
  template:
    metadata: {labels: {app.kubernetes.io/name: worker}}
"""
POLICY = """
kind: NetworkPolicy
spec:
  podSelector: {matchLabels: {app.kubernetes.io/name: worker}}
  policyTypes: [Ingress]
  ingress:
    - from: {peers}
"""
WORKFLOW_JOBS = """
permissions: {contents: read}
jobs:
  fast: {}
  images: {}
  review-flags: {}
  publish:
    if: {condition}
    needs: {needs}
    environment: production
    permissions: {packages: write}
    steps:
      - name: Run make release
        if: vars.DEPLOY_REPOSITORY != ''
        run: make release DEPLOY_DIR=deploy-repository
"""


def server(
    init_image: str = "dogear-core-server", init_url: str = "postgresql+psycopg://database"
) -> str:
    return SERVER.replace("{init_image}", init_image).replace("{init_url}", init_url)


@pytest.mark.parametrize(
    ("manifest", "problem"),
    [
        ("kind: Secret", "a Secret belongs to an instance"),
        ("kind: LimitRange", "a LimitRange belongs to an instance"),
        ("metadata: {namespace: dogear}", "the key namespace belongs to an instance"),
        ("rules: [{host: example.org}]", "the key host belongs to an instance"),
        ("resources: {limits: {memory: 1Gi}}", "the key resources belongs to an instance"),
        ("images: [{name: dogear-worker, newTag: x}]", "the key images belongs to an instance"),
        (
            "{kind: Kustomization, namespace: dogear, resources: [worker.yaml]}",
            "the key namespace belongs to an instance",
        ),
        (
            "image: ghcr.io/someone/dogear-worker",
            "the image ghcr.io/someone/dogear-worker names a registry or a tag",
        ),
        ("image: dogear-worker:1", "the image dogear-worker:1 names a registry or a tag"),
        ("env: [{name: API_TOKEN, value: abc}]", "API_TOKEN does not come from a Secret"),
    ],
)
def test_an_instance_detail_is_found(manifest: str, problem: str) -> None:
    assert instance_details(documents(manifest)) == [problem]


def test_a_secret_reference_is_no_instance_detail() -> None:
    manifest = "env: [{name: DATABASE_PASSWORD, valueFrom: {secretKeyRef: {name: s, key: p}}}]"
    assert instance_details(documents(manifest)) == []


def test_migrations_in_the_init_container_of_the_core_server_are_accepted() -> None:
    assert migration_problems(documents(server())) == []


def test_a_core_server_without_a_migrating_init_container_is_found() -> None:
    manifest = server().replace("dogear_adapters.postgres.migrate", "dogear_api.serve")
    assert migration_problems(documents(manifest)) == [
        "no init container of the core server applies the migrations"
    ]


def test_migrations_in_another_image_are_found() -> None:
    assert migration_problems(documents(server(init_image="postgres"))) == [
        "the migrations run in another image than the core server"
    ]


def test_migrations_on_another_database_are_found() -> None:
    assert migration_problems(documents(server(init_url="postgresql+psycopg://other"))) == [
        f"the migrations read another {DATABASE_URL}"
    ]


def test_a_core_server_without_a_database_is_found() -> None:
    manifest = (
        "{kind: Deployment, metadata: {name: core-server},"
        " spec: {template: {spec: {containers: [{name: core-server}]}}}}"
    )
    assert migration_problems(documents(manifest)) == [f"the core server reads no {DATABASE_URL}"]


def isolation(peers: str) -> list[str]:
    return worker_isolation(
        documents("---".join([server(), WORKER, POLICY.replace("{peers}", peers)]))
    )


def test_a_worker_open_to_the_core_server_alone_is_accepted() -> None:
    assert isolation("[{podSelector: {matchLabels: {app.kubernetes.io/name: core-server}}}]") == []


def test_a_worker_without_a_policy_is_found() -> None:
    assert worker_isolation(documents("---".join([server(), WORKER]))) == [
        "no NetworkPolicy selects the worker"
    ]


def test_a_rule_without_sources_is_found() -> None:
    assert isolation("[]") == ["a rule of the worker admits every source"]


def test_a_source_that_matches_no_core_server_is_found() -> None:
    assert isolation("[{podSelector: {matchLabels: {app.kubernetes.io/name: core}}}]") == [
        "a rule of the worker admits more than the core server"
    ]


def test_a_source_in_another_namespace_is_found() -> None:
    peers = (
        "[{namespaceSelector: {},"
        " podSelector: {matchLabels: {app.kubernetes.io/name: core-server}}}]"
    )
    assert isolation(peers) == ["a rule of the worker admits more than the core server"]


MAIN = "github.event_name == 'push' && github.ref == 'refs/heads/main'"
RELEASE_CONDITION = "        if: vars.DEPLOY_REPOSITORY != ''\n"


def workflow(
    condition: str = MAIN,
    needs: str = "[fast, images]",
    release_condition: str = RELEASE_CONDITION,
    images: str = "{}",
) -> object:
    jobs = WORKFLOW_JOBS.replace("{condition}", f'"{condition}"').replace("{needs}", needs)
    jobs = jobs.replace("images: {}", f"images: {images}")
    return documents(jobs.replace(RELEASE_CONDITION, release_condition))[0]


def test_a_publish_job_after_every_check_is_accepted() -> None:
    assert publish_problems(workflow()) == []


def test_a_check_that_publish_does_not_wait_for_is_found() -> None:
    assert publish_problems(workflow(needs="[fast]")) == [
        "publish waits for other jobs than fast, images"
    ]


def test_publish_on_a_pull_request_is_found() -> None:
    assert publish_problems(workflow(condition="always()")) == [
        "publish runs on more than a push of the main branch"
    ]


def test_a_release_without_a_deploy_repository_is_found() -> None:
    assert publish_problems(workflow(release_condition="")) == [
        "the step Run make release runs without a deploy repository"
    ]


def test_a_publish_job_in_a_concurrency_group_is_found() -> None:
    found = workflow()
    publish = field(found, "jobs", "publish")
    assert is_mapping(publish)
    publish["concurrency"] = {"group": "publish", "cancel-in-progress": False}
    assert publish_problems(found) == ["a waiting publish job can be cancelled"]


def test_a_job_besides_publish_that_writes_packages_is_found() -> None:
    assert publish_problems(workflow(images="{permissions: {packages: write}}")) == [
        "a job other than publish may write packages"
    ]
