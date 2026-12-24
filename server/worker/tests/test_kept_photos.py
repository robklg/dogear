"""The photos that a developer keeps, and where the worker refuses to keep any."""

import asyncio
import re
from collections.abc import Sequence
from pathlib import Path
from typing import override

import pytest
import uvicorn
from pydantic import BaseModel

from dogear_worker.app import PAGE_READER_VARIABLE, ConfigurationError, page_reader_from
from dogear_worker.kept_photos import KEEP_PHOTOS_VARIABLE, KeepingPageReader
from dogear_worker.page_reading import read_pages
from dogear_worker.ports import BrokenOutput, PageReader, PagesRead, ProviderUnavailable
from dogear_worker.providers.fixed_page_reader import FIXED_PAGES, FixedPageReader
from dogear_worker.serve import main

PHOTO = b"\xff\xd8 the bytes of a photo"


class Answers(PageReader):
    def __init__(self, answer: PagesRead | BrokenOutput | ProviderUnavailable) -> None:
        self.answer: PagesRead | BrokenOutput | ProviderUnavailable = answer

    @override
    async def read_pages(
        self, content: bytes, media_type: str, language: str, broken: Sequence[str]
    ) -> PagesRead | BrokenOutput | ProviderUnavailable:
        return self.answer


class Kept(BaseModel):
    """The record beside a photo."""

    language: str
    rules_broken_before: list[str]
    outcome: str
    answer: PagesRead | dict[str, list[str]]


def kept_beside(photo: Path) -> Kept:
    return Kept.model_validate_json(photo.with_suffix(".json").read_text(encoding="utf-8"))


@pytest.mark.requirement("PRIV-006")
def test_a_photo_is_kept_with_the_answer_of_each_attempt(tmp_path: Path) -> None:
    folder = tmp_path / "photos"
    reader = KeepingPageReader(Answers(FIXED_PAGES), folder)
    broken = ("number: at least 1",)

    first = asyncio.run(reader.read_pages(PHOTO, "image/jpeg", "nl", ()))
    _ = asyncio.run(reader.read_pages(PHOTO, "image/png", "nl", broken))

    assert first == FIXED_PAGES
    assert len(list(folder.iterdir())) == 4
    (photo,), (second,) = folder.glob("*.jpg"), folder.glob("*.png")
    assert photo.read_bytes() == PHOTO
    kept = kept_beside(photo)
    assert (kept.language, kept.outcome) == ("nl", "PagesRead")
    assert isinstance(kept.answer, PagesRead)
    assert kept.answer.pages[0] == FIXED_PAGES.pages[0]
    assert kept_beside(second).rules_broken_before == list(broken)


@pytest.mark.requirement("PRIV-006")
@pytest.mark.parametrize("answer", [ProviderUnavailable(), BrokenOutput(("output: cut",))])
def test_a_photo_without_pages_is_kept_too(
    answer: BrokenOutput | ProviderUnavailable, tmp_path: Path
) -> None:
    reader = KeepingPageReader(Answers(answer), tmp_path)

    given = asyncio.run(reader.read_pages(PHOTO, "image/jpeg", "nl", ()))

    assert given == answer
    (photo,) = tmp_path.glob("*.jpg")
    assert kept_beside(photo).outcome == type(answer).__name__


@pytest.mark.requirement("PRIV-006")
def test_a_photo_that_runs_out_of_time_says_so(tmp_path: Path) -> None:
    class Slow(Answers):
        @override
        async def read_pages(
            self, content: bytes, media_type: str, language: str, broken: Sequence[str]
        ) -> PagesRead | BrokenOutput | ProviderUnavailable:
            await asyncio.sleep(60)
            return self.answer

    reader = KeepingPageReader(Slow(FIXED_PAGES), tmp_path)

    _ = asyncio.run(read_pages(reader, PHOTO, "image/jpeg", "nl", time_limit=0.01))

    (photo,) = tmp_path.glob("*.jpg")
    assert kept_beside(photo).outcome == "no answer in time"


@pytest.mark.requirement("PRIV-006")
def test_only_the_developer_can_read_what_is_kept(tmp_path: Path) -> None:
    reader = KeepingPageReader(Answers(FIXED_PAGES), tmp_path)

    _ = asyncio.run(reader.read_pages(PHOTO, "image/jpeg", "nl", ()))

    assert {path.stat().st_mode & 0o777 for path in tmp_path.iterdir()} == {0o600}


def test_a_folder_that_cannot_be_written_stops_the_start(tmp_path: Path) -> None:
    closed = tmp_path / "closed"
    closed.mkdir(mode=0o500)

    with pytest.raises(ConfigurationError):
        _ = page_reader_from({PAGE_READER_VARIABLE: "fixed", KEEP_PHOTOS_VARIABLE: str(closed)})


@pytest.mark.requirement("PRIV-006")
def test_the_image_of_the_worker_keeps_no_photo(started: list[str]) -> None:
    """The image starts the process with the arguments of its last line."""
    dockerfile = Path(__file__).parents[3] / "Dockerfile"
    command = re.search(r'"dogear_worker\.serve", (.+)\]', dockerfile.read_text("utf-8"))
    assert command is not None
    given = [found[1] for found in re.finditer(r'"([^"]+)"', command[1])]
    assert "--host" in given

    with pytest.raises(SystemExit):
        main(given)

    assert started == []


@pytest.mark.requirement("PRIV-006")
def test_no_photo_is_kept_unless_the_configuration_names_a_folder(tmp_path: Path) -> None:
    fixed = {PAGE_READER_VARIABLE: "fixed"}

    assert isinstance(page_reader_from(fixed), FixedPageReader)
    assert isinstance(page_reader_from({**fixed, KEEP_PHOTOS_VARIABLE: ""}), FixedPageReader)
    kept = page_reader_from({**fixed, KEEP_PHOTOS_VARIABLE: str(tmp_path)})
    assert isinstance(kept, KeepingPageReader)


@pytest.mark.requirement("PRIV-006")
def test_a_folder_in_a_repository_or_a_relative_one_is_refused(tmp_path: Path) -> None:
    repository = tmp_path / "repository"
    (repository / ".git").mkdir(parents=True)
    link = tmp_path / "link"
    link.symlink_to(repository, target_is_directory=True)

    for folder in (str(repository), str(repository / "a" / "b"), str(link), "photos"):
        with pytest.raises(ConfigurationError):
            _ = page_reader_from({PAGE_READER_VARIABLE: "fixed", KEEP_PHOTOS_VARIABLE: folder})


@pytest.fixture
def started(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> list[str]:
    """The apps that the process starts, while it is told to keep photos."""
    apps: list[str] = []

    def run(app: str, **_: object) -> None:
        apps.append(app)

    monkeypatch.setattr(uvicorn, "run", run)
    monkeypatch.setenv(KEEP_PHOTOS_VARIABLE, str(tmp_path))
    return apps


@pytest.mark.requirement("PRIV-006")
@pytest.mark.parametrize("host", ["::", "192.0.2.1", "dogear.internal"])
def test_a_worker_that_others_reach_keeps_no_photo(host: str, started: list[str]) -> None:
    with pytest.raises(SystemExit):
        main(["--host", host])

    assert started == []


@pytest.mark.requirement("PRIV-006")
@pytest.mark.parametrize("host", ["127.0.0.1", "localhost", "::1"])
def test_a_worker_on_this_device_can_keep_photos(host: str, started: list[str]) -> None:
    main(["--host", host])

    assert len(started) == 1
