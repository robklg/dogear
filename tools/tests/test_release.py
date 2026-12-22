# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of the deploy commit that `make release` writes into a deploy repository.

Each test makes a source repository with a deploy/ directory and commits,
and a deploy directory, in a temporary directory. The requirement markers
are the ones that pytest reads, so this file needs pytest.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path
from typing import final

import pytest

from tools.release import Outcome, release

REGISTRY = "registry.example.org/someone"
IMAGES = ("core-server", "worker")
KUSTOMIZATION = "resources:\n  - worker.yaml\n"


@final
class Source:
    """A repository of the app, with deploy/ and a commit for each version."""

    def __init__(self, root: Path) -> None:
        self.root = root
        _ = self.git("init", "--quiet", "--initial-branch=main")
        (root / "deploy").mkdir()
        _ = (root / "deploy" / "kustomization.yaml").write_text(KUSTOMIZATION, encoding="utf-8")

    def git(self, *arguments: str) -> str:
        completed = subprocess.run(
            ["git", *arguments], cwd=self.root, capture_output=True, text=True, check=True
        )
        return completed.stdout.strip()

    def commit(self, name: str, content: str) -> str:
        _ = (self.root / "deploy" / name).write_text(content, encoding="utf-8")
        _ = self.git("add", "--all")
        _ = self.git("commit", "--quiet", "--message", f"test: {name}")
        return self.git("rev-parse", "HEAD")

    def switch(self, commit: str) -> None:
        _ = self.git("switch", "--quiet", "--detach", commit)


@pytest.fixture
def source(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Source:
    # A git hook that runs these tests sets GIT_ variables for its own repository.
    for name in [name for name in os.environ if name.startswith("GIT_")]:
        monkeypatch.delenv(name)
    for name, value in {
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_AUTHOR_NAME": "Example",
        "GIT_AUTHOR_EMAIL": "author@example.com",
        "GIT_COMMITTER_NAME": "Example",
        "GIT_COMMITTER_EMAIL": "author@example.com",
    }.items():
        monkeypatch.setenv(name, value)
    (tmp_path / "source").mkdir()
    return Source(tmp_path / "source")


@pytest.fixture
def target(tmp_path: Path) -> Path:
    (tmp_path / "target").mkdir()
    _ = (tmp_path / "target" / "kustomization.yaml").write_text(
        "resources:\n  - base\n", encoding="utf-8"
    )
    return tmp_path / "target"


def files(directory: Path) -> dict[str, str]:
    return {path.name: path.read_text(encoding="utf-8") for path in sorted(directory.iterdir())}


@pytest.mark.requirement("DEPLOY-005")
def test_a_first_release_writes_the_base_its_version_and_the_image_tags(
    source: Source, target: Path
) -> None:
    commit = source.commit("worker.yaml", "kind: Deployment\n")
    assert release(source.root, target, REGISTRY, IMAGES) is Outcome.RELEASED
    base = files(target / "base")
    assert sorted(base) == ["VERSION", "kustomization.yaml", "worker.yaml"]
    assert base["VERSION"] == f"{commit}\n"
    assert base["worker.yaml"] == "kind: Deployment\n"
    assert base["kustomization.yaml"] == KUSTOMIZATION + (
        "images:\n"
        "  - name: dogear-core-server\n"
        f"    newName: {REGISTRY}/dogear-core-server\n"
        f"    newTag: {commit}\n"
        "  - name: dogear-worker\n"
        f"    newName: {REGISTRY}/dogear-worker\n"
        f"    newTag: {commit}\n"
    )
    kustomization = (target / "kustomization.yaml").read_text(encoding="utf-8")
    assert kustomization == "resources:\n  - base\n"


@pytest.mark.requirement("DEPLOY-005")
def test_a_newer_commit_replaces_the_base(source: Source, target: Path) -> None:
    _ = source.commit("worker.yaml", "old\n")
    _ = release(source.root, target, REGISTRY, IMAGES)
    newer = source.commit("worker.yaml", "new\n")
    assert release(source.root, target, REGISTRY, IMAGES) is Outcome.RELEASED
    assert files(target / "base")["VERSION"] == f"{newer}\n"
    assert files(target / "base")["worker.yaml"] == "new\n"


@pytest.mark.requirement("DEPLOY-005")
def test_an_older_commit_is_refused_and_changes_nothing(source: Source, target: Path) -> None:
    older = source.commit("worker.yaml", "old\n")
    _ = source.commit("worker.yaml", "new\n")
    _ = release(source.root, target, REGISTRY, IMAGES)
    before = files(target / "base")
    source.switch(older)
    assert release(source.root, target, REGISTRY, IMAGES) is Outcome.NEWER_DEPLOYED
    assert files(target / "base") == before


@pytest.mark.requirement("DEPLOY-005")
def test_the_deployed_commit_is_not_released_again(source: Source, target: Path) -> None:
    _ = source.commit("worker.yaml", "kind: Deployment\n")
    _ = release(source.root, target, REGISTRY, IMAGES)
    before = files(target / "base")
    assert release(source.root, target, REGISTRY, IMAGES) is Outcome.DEPLOYED_ALREADY
    assert files(target / "base") == before


@pytest.mark.requirement("DEPLOY-005")
def test_a_commit_beside_the_deployed_one_is_released(source: Source, target: Path) -> None:
    # The deployed commit is unknown to the history, after that history was rewritten.
    _ = source.commit("worker.yaml", "kind: Deployment\n")
    (target / "base").mkdir()
    _ = (target / "base" / "VERSION").write_text(f"{'0' * 40}\n", encoding="utf-8")
    assert release(source.root, target, REGISTRY, IMAGES) is Outcome.RELEASED


def test_a_file_removed_from_deploy_leaves_the_base(source: Source, target: Path) -> None:
    _ = source.commit("browser-app.yaml", "kind: Deployment\n")
    _ = release(source.root, target, REGISTRY, IMAGES)
    (source.root / "deploy" / "browser-app.yaml").unlink()
    _ = source.commit("worker.yaml", "kind: Deployment\n")
    _ = release(source.root, target, REGISTRY, IMAGES)
    assert "browser-app.yaml" not in files(target / "base")


def test_only_the_manifests_of_deploy_reach_the_base(source: Source, target: Path) -> None:
    _ = (source.root / "deploy" / "CLAUDE.md").write_text("# Deployment\n", encoding="utf-8")
    _ = source.commit("worker.yaml", "kind: Deployment\n")
    _ = release(source.root, target, REGISTRY, IMAGES)
    assert "CLAUDE.md" not in files(target / "base")


def test_a_change_to_deploy_that_is_not_committed_is_refused(source: Source, target: Path) -> None:
    _ = source.commit("worker.yaml", "kind: Deployment\n")
    _ = (source.root / "deploy" / "worker.yaml").write_text("edited\n", encoding="utf-8")
    assert release(source.root, target, REGISTRY, IMAGES) is Outcome.NOT_COMMITTED
    assert not (target / "base").exists()
