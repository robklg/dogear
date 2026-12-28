"""The command `export-kept`: from a complaint to the archive of what was kept."""

import asyncio
import io
import json
import sys
import tarfile
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime, timedelta
from typing import override
from uuid import UUID

import httpx
import pytest
from pydantic import BaseModel

from dogear_adapters.fakes import (
    FixedClock,
    MemoryDatabase,
    ScriptedDictionary,
    ScriptedRawAnswerModels,
)
from dogear_adapters.worker_client import (
    HttpAssessor,
    HttpPageReader,
    HttpRawAnswerModels,
    HttpUnderlineFinder,
)
from dogear_api import cli
from dogear_api.composition import Keeping, Wiring
from dogear_api.kept_archive import write_archive
from dogear_application.kept import KeptUseCases, RetentionPeriod, Wanted
from dogear_application.ports import DictionaryEntry, KeptPhoto, RawAnswer, ReadPages
from dogear_domain.accounts import Account, BirthDate
from dogear_domain.books import Book
from dogear_domain.identifiers import AccountId, ReadingSessionId, ScanId
from dogear_domain.photo import Photo
from dogear_domain.reading import GivenInterval, Legibility, Reading, ReadPage, Scan
from dogear_domain.words import Way
from dogear_worker.app import add_word_finders, build_app
from dogear_worker.providers.fixed import FixedProvider
from dogear_worker.providers.fixed_hard_word_finder import FixedHardWordFinder
from dogear_worker.providers.fixed_page_reader import FixedPageReader
from dogear_worker.providers.fixed_recogniser import FixedRecogniser
from dogear_worker.providers.fixed_underline_finder import FixedUnderlineFinder

START = datetime(2026, 3, 14, 16, 0, tzinfo=UTC)
OWL_SESSION = ReadingSessionId(UUID("0190aaaa-0000-7000-8000-000000000001"))
FOX_SESSION = ReadingSessionId(UUID("0190bbbb-0000-7000-8000-000000000002"))
OWL_SCAN = ScanId(UUID(int=301))
OWL_REFUSED = ScanId(UUID(int=302))
FOX_SCAN = ScanId(UUID(int=303))
OWL_PHOTO = b"\xff\xd8\xff\xe0 owls " + bytes(range(256))
REFUSED_PHOTO = b"\x89PNG\r\n\x1a\n no page"
FOX_PHOTO = b"\xff\xd8\xff\xe0 a fox"
RAW_TEXT = 'the raw text,\nword for word: "é"\n'
# The second reading interval of the owl session is of the next day.
NEXT_DAY = date(2026, 3, 15)
EARLIER = "Owls gather"


class AboutAnswer(BaseModel):
    kind: str
    model_id: str
    own_language: str | None = None
    youngest: int | None = None
    oldest: int | None = None


class Said(BaseModel):
    word: str
    held: bool
    text: str | None = None
    sources: list[str] | None = None


class AboutLookup(BaseModel):
    dictionary: list[Said]


class Text(BaseModel):
    text: str


class Read(BaseModel):
    pages: list[Text]


class AboutPhoto(BaseModel):
    read: Read | None
    raw_answers: list[AboutAnswer]


class Titled(BaseModel):
    title: str


class Aimed(BaseModel):
    goals: list[str]


class Word(BaseModel):
    text: str
    explanation: Text


class Asked(BaseModel):
    questions: list[object]


class Stored(BaseModel):
    reader: str
    book: Titled
    session: Aimed
    unknown_words: list[Word]
    assessment: Asked


def raw(text: str = RAW_TEXT) -> RawAnswer:
    return RawAnswer(text, "end_turn", "a-model", "a-version")


@dataclass(frozen=True, slots=True)
class Household:
    wiring: Wiring
    models: ScriptedRawAnswerModels

    @property
    def kept(self) -> KeptUseCases:
        return self.wiring.kept


async def account(wiring: Wiring, name: str) -> AccountId:
    created = await wiring.accounts.create(name, "reader", "open sesame")
    assert isinstance(created, Account)
    return created.id


async def scan(
    wiring: Wiring, reader: AccountId, session: ReadingSessionId, scan_id: ScanId, photo: bytes
) -> None:
    _ = await wiring.reading.scan(reader, session, scan_id, photo, START)


def pages(number: int, text: str) -> ReadPages:
    page = ReadPage(number=number, text=text, framing="whole", legibility="clear")
    return ReadPages(pages=[page], model="a-model")


@pytest.fixture
async def household(wiring: Wiring) -> Household:
    """An owl reader with two photos, one without a page, and a fox reader with one."""
    models = ScriptedRawAnswerModels(
        page_answers=[raw()], underlines=["morsel"], underline_answers=[raw("underlined")]
    )
    wiring = replace(wiring, keeping=Keeping(RetentionPeriod(7), models))
    clock = wiring.clock
    assert isinstance(clock, FixedClock)
    owl = await account(wiring, "Owlet")
    fox = await account(wiring, "Kit")
    async with wiring.database.begin() as work:
        await work.accounts.set_tier(owl, BirthDate(date(2016, 5, 4)), None)

    owls = await wiring.books.add(owl, "Three Owls at Night", "en", None)
    assert isinstance(owls, Book)
    # An earlier reading session of the same book, with a story note.
    earlier = ReadingSessionId(UUID("0190cccc-0000-7000-8000-000000000003"))
    before = START - timedelta(days=1)
    _ = await wiring.reading.start(owl, earlier, owls.id, before)
    _ = await wiring.reading.stop(owl, earlier, before + timedelta(minutes=20))
    models.pages = pages(11, f"{EARLIER} on the old branch.")
    await scan(wiring, owl, earlier, ScanId(UUID(int=300)), OWL_PHOTO)
    _ = await wiring.reading.complete_without_summary(owl, earlier, before + timedelta(minutes=21))
    async with wiring.database.begin() as work:
        await work.story_notes.mark(earlier, UUID(int=1), before)
    assert await wiring.story_notes.write_next()
    async with wiring.database.begin() as work:
        await work.kept.forget_photo(earlier, ScanId(UUID(int=300)))

    _ = await wiring.reading.start(owl, OWL_SESSION, owls.id, START, ["vocabulary"])
    _ = await wiring.reading.stop(owl, OWL_SESSION, START + timedelta(minutes=20))
    models.pages = pages(12, "The owl ate a morsel of cheese.")
    await scan(wiring, owl, OWL_SESSION, OWL_SCAN, OWL_PHOTO)
    models.pages = ReadPages(pages=[], model="a-model")
    clock.advance(timedelta(seconds=1))
    await scan(wiring, owl, OWL_SESSION, OWL_REFUSED, REFUSED_PHOTO)
    intervals = [
        GivenInterval(START, START + timedelta(minutes=20)),
        GivenInterval(START + timedelta(days=1), START + timedelta(days=1, minutes=5)),
    ]
    _ = await wiring.reading.record_timer(owl, OWL_SESSION, intervals)
    _ = await wiring.reading.complete_without_summary(
        owl, OWL_SESSION, START + timedelta(days=1, minutes=6), [("cheese", "typed")]
    )
    assert await wiring.reading.pages_complete(owl, OWL_SESSION, "nl") is None
    models.assessment_answers = [raw("first try"), raw("second try")]
    clock.advance(timedelta(seconds=1))
    assert await wiring.assessment.assess_next()

    foxes = await wiring.books.add(fox, "The Fox and the Crow", "nl", None)
    assert isinstance(foxes, Book)
    _ = await wiring.reading.start(fox, FOX_SESSION, foxes.id, START + timedelta(hours=1))
    _ = await wiring.reading.stop(fox, FOX_SESSION, START + timedelta(hours=2))
    models.pages = pages(40, "De vos ziet een raaf.")
    models.page_answers = []
    await scan(wiring, fox, FOX_SESSION, FOX_SCAN, FOX_PHOTO)
    # A reading session from before days were kept.
    database = wiring.database
    assert isinstance(database, MemoryDatabase)
    database.state.sessions[FOX_SESSION] = replace(database.state.sessions[FOX_SESSION], day=None)
    return Household(wiring, models)


async def exported(kept: KeptUseCases, wanted: Wanted) -> tuple[int, dict[str, bytes]]:
    stream = io.BytesIO()
    status = await write_archive(kept, wanted, stream)
    return status, contents(stream.getvalue())


def contents(archive: bytes) -> dict[str, bytes]:
    found: dict[str, bytes] = {}
    with tarfile.open(fileobj=io.BytesIO(archive)) as opened:
        for member in opened.getmembers():
            assert member.mode == 0o600
            extracted = opened.extractfile(member)
            assert extracted is not None
            found[member.name] = extracted.read()
    return found


def photos(files: dict[str, bytes]) -> set[bytes]:
    return {content for name, content in files.items() if name.endswith((".jpg", ".png"))}


OWL_FOLDER = "kept/2026-03-14-0190aaaa"
FOX_FOLDER = "kept/2026-03-14-0190bbbb"


@pytest.mark.requirement("KEPT-002")
@pytest.mark.parametrize(
    ("wanted", "found"),
    [
        (Wanted(reader="owlet"), {OWL_PHOTO, REFUSED_PHOTO}),
        (Wanted(reader="Kit"), {FOX_PHOTO}),
        (Wanted(book="owls AT"), {OWL_PHOTO, REFUSED_PHOTO}),
        (Wanted(day=date(2026, 3, 14)), {OWL_PHOTO, REFUSED_PHOTO, FOX_PHOTO}),
        (Wanted(day=NEXT_DAY), {OWL_PHOTO, REFUSED_PHOTO}),
        (Wanted(page=40), {FOX_PHOTO}),
        (Wanted(word="CHEESE!"), {OWL_PHOTO, REFUSED_PHOTO}),
        (Wanted(word="Morsel"), {OWL_PHOTO, REFUSED_PHOTO}),
        (Wanted(session=FOX_SESSION), {FOX_PHOTO}),
        (Wanted(photo=OWL_REFUSED), {REFUSED_PHOTO}),
        (Wanted(reader="Owlet", page=12), {OWL_PHOTO, REFUSED_PHOTO}),
        (Wanted(), {OWL_PHOTO, REFUSED_PHOTO, FOX_PHOTO}),
    ],
)
async def test_a_reading_session_is_found_by_what_a_complaint_names(
    household: Household, wanted: Wanted, found: set[bytes]
) -> None:
    status, files = await exported(household.kept, wanted)

    assert status == 0
    assert photos(files) == found


@pytest.mark.requirement("KEPT-002")
@pytest.mark.parametrize(
    "wanted",
    [
        Wanted(reader="Owl"),
        Wanted(book="whales"),
        Wanted(day=date(2026, 1, 1)),
        Wanted(page=99),
        Wanted(word="chees"),
        Wanted(reader="Kit", page=12),
    ],
)
async def test_a_choice_that_matches_nothing_gives_an_empty_archive(
    household: Household, wanted: Wanted, capsys: pytest.CaptureFixture[str]
) -> None:
    status, files = await exported(household.kept, wanted)

    assert (status, files) == (1, {})
    assert "nothing is kept" in capsys.readouterr().err


@pytest.mark.requirement("KEPT-002")
@pytest.mark.parametrize(
    ("right_number", "legibility"),
    # A page that prints no number, and one whose number was misread.
    [(None, "clear"), (73, "poor")],
)
async def test_a_page_is_found_by_the_number_that_the_app_tells_of_it(
    wiring: Wiring, right_number: int | None, legibility: Legibility
) -> None:
    left = ReadPage(number=12, text="The owl sat.", framing="whole", legibility="clear")
    right = ReadPage(number=right_number, text="It flew.", framing="whole", legibility=legibility)
    models = ScriptedRawAnswerModels()
    models.pages = ReadPages(pages=[left, right], model="a-model")
    wiring = replace(wiring, keeping=Keeping(RetentionPeriod(7), models))
    reader = await account(wiring, "Owlet")
    book = await wiring.books.add(reader, "Three Owls", "en", None)
    assert isinstance(book, Book)
    _ = await wiring.reading.start(reader, OWL_SESSION, book.id, START)
    _ = await wiring.reading.stop(reader, OWL_SESSION, START + timedelta(minutes=20))
    await scan(wiring, reader, OWL_SESSION, OWL_SCAN, OWL_PHOTO)

    status, files = await exported(wiring.kept, Wanted(page=13))

    assert status == 0
    assert photos(files) == {OWL_PHOTO}


@pytest.mark.requirement("KEPT-002")
async def test_the_archive_holds_each_photo_each_raw_answer_and_what_is_stored(
    household: Household,
) -> None:
    _, files = await exported(household.kept, Wanted(session=OWL_SESSION))

    first = f"{OWL_FOLDER}/01-{OWL_SCAN}"
    second = f"{OWL_FOLDER}/02-{OWL_REFUSED}"
    assert sorted(files) == sorted(
        [
            "kept/.gitignore",
            f"{OWL_FOLDER}/reading-session.json",
            f"{OWL_FOLDER}/earlier-story-notes.json",
            f"{first}.jpg",
            f"{first}.json",
            f"{first}.page_reading-1.txt",
            f"{first}.underlines-1.txt",
            f"{second}.png",
            f"{second}.json",
            # No page was found, so the search for underlines was not waited for.
            f"{second}.page_reading-1.txt",
            f"{OWL_FOLDER}/assessment-1.txt",
            f"{OWL_FOLDER}/assessment-1.json",
            f"{OWL_FOLDER}/assessment-2.txt",
            f"{OWL_FOLDER}/assessment-2.json",
        ]
    )
    assert files["kept/.gitignore"] == b"*\n"
    assert files[f"{first}.jpg"] == OWL_PHOTO
    assert files[f"{second}.png"] == REFUSED_PHOTO
    assert files[f"{first}.page_reading-1.txt"] == RAW_TEXT.encode()
    assert files[f"{OWL_FOLDER}/assessment-2.txt"] == b"second try"
    told = household.models.assessed[-1]
    assessment = AboutAnswer.model_validate_json(files[f"{OWL_FOLDER}/assessment-1.json"])
    assert "dictionary" not in json.loads(files[f"{OWL_FOLDER}/assessment-1.json"])
    assert assessment == AboutAnswer(
        kind="assessment",
        model_id="a-model",
        own_language="nl",
        youngest=told.youngest,
        oldest=told.oldest,
    )
    photo = AboutPhoto.model_validate_json(files[f"{first}.json"])
    assert photo.read is not None
    assert photo.read.pages[0].text == "The owl ate a morsel of cheese."
    assert [each.kind for each in photo.raw_answers] == ["page_reading", "underlines"]
    assert AboutPhoto.model_validate_json(files[f"{second}.json"]).read is None
    assert EARLIER not in files[f"{OWL_FOLDER}/reading-session.json"].decode()
    assert "Something happens" in files[f"{OWL_FOLDER}/earlier-story-notes.json"].decode()
    stored = Stored.model_validate_json(files[f"{OWL_FOLDER}/reading-session.json"])
    assert (stored.reader, stored.book.title) == ("Owlet", "Three Owls at Night")
    assert stored.session.goals == ["vocabulary"]
    assert stored.unknown_words[0].text == "cheese"
    assert stored.unknown_words[0].explanation.text == "What cheese means."
    assert stored.assessment.questions


@pytest.mark.requirement("KEPT-002")
async def test_no_file_name_names_a_person_or_a_book_and_no_file_holds_an_age_given(
    household: Household,
) -> None:
    _, files = await exported(household.kept, Wanted())

    names = " ".join(files).lower()
    for personal in ("owlet", "kit", "owls", "crow", "2016"):
        assert personal not in names
    everything = b" ".join(files.values()).decode("utf-8", "replace")
    for hidden in ("2016-05-04", "birth", "given_tier", "password"):
        assert hidden not in everything


@pytest.mark.requirement("KEPT-002")
async def test_a_photo_without_a_raw_answer_of_an_unfinished_session_is_written(
    household: Household,
) -> None:
    _, files = await exported(household.kept, Wanted(session=FOX_SESSION))

    photo = f"{FOX_FOLDER}/01-{FOX_SCAN}"
    assert files[f"{photo}.jpg"] == FOX_PHOTO
    assert json.loads(files[f"{photo}.json"])["raw_answers"] == []
    assert not any(name.endswith(".txt") for name in files)


@pytest.mark.requirement("KEPT-002")
async def test_two_reading_sessions_whose_folders_would_be_named_alike_stay_apart(
    household: Household,
) -> None:
    alike = ReadingSessionId(UUID("0190aaaa-0000-7000-8000-000000000009"))
    async with household.wiring.database.begin() as work:
        stored = await work.reading_sessions.read(OWL_SESSION)
        assert stored is not None
        _ = await work.reading_sessions.add(
            Reading(
                alike, stored.reader, stored.book, stored.started_at, day=stored.started_at.date()
            )
        )
        await work.kept.add_photo(
            KeptPhoto(ScanId(UUID(int=400)), alike, Photo(FOX_PHOTO, "image/jpeg"), START)
        )

    _, files = await exported(household.kept, Wanted(reader="owlet"))

    folders = {name.split("/")[1] for name in files if name.endswith("reading-session.json")}
    assert len(folders) == 2


@dataclass(frozen=True, slots=True)
class WatchedKept(KeptUseCases):
    """Notes how much of the archive is written at each photo that is asked for."""

    stream: io.BytesIO = field(default_factory=io.BytesIO)
    written: list[int] = field(default_factory=list[int])

    @override
    async def photo(self, scan: ScanId) -> KeptPhoto | None:
        self.written.append(self.stream.tell())
        return await KeptUseCases.photo(self, scan)


@pytest.mark.requirement("KEPT-002")
async def test_one_photo_is_written_before_the_next_is_asked_for(wiring: Wiring) -> None:
    size = 100_000
    wiring = replace(wiring, keeping=Keeping(RetentionPeriod(7), ScriptedRawAnswerModels()))
    reader = await account(wiring, "Owlet")
    book = await wiring.books.add(reader, "Three Owls", "en", None)
    assert isinstance(book, Book)
    _ = await wiring.reading.start(reader, OWL_SESSION, book.id, START)
    _ = await wiring.reading.stop(reader, OWL_SESSION, START + timedelta(minutes=20))
    for number in range(3):
        photo = b"\xff\xd8\xff" + bytes([number]) * size
        await scan(wiring, reader, OWL_SESSION, ScanId(UUID(int=500 + number)), photo)
    stream = io.BytesIO()
    written: list[int] = []
    watched = WatchedKept(wiring.database, wiring.clock, RetentionPeriod(7), stream, written)

    assert await write_archive(watched, Wanted(), stream) == 0

    # The stream holds back less than one block.
    assert [at >= number * size for number, at in enumerate(written)] == [True, True, True]


@dataclass(frozen=True, slots=True)
class Instance:
    wiring: Wiring

    async def close(self) -> None:
        return None


@pytest.mark.requirement("KEPT-002")
@pytest.mark.parametrize(
    "arguments",
    [
        ["--reader", "owlet", "--book", "owls", "--day", "2026-03-15", "--page", "12"],
        ["--word", "cheese", "--session", str(OWL_SESSION)],
        ["--photo", str(OWL_SCAN)],
    ],
)
async def test_the_command_writes_the_archive_to_standard_output(
    household: Household,
    arguments: Sequence[str],
    monkeypatch: pytest.MonkeyPatch,
    capsysbinary: pytest.CaptureFixture[bytes],
) -> None:
    monkeypatch.setattr(cli, "production", lambda: Instance(household.wiring))

    status = await asyncio.to_thread(cli.main, ["export-kept", *arguments])

    written = capsysbinary.readouterr()
    assert status == 0
    assert OWL_PHOTO in photos(contents(written.out))
    assert b"2026-03-14-0190aaaa" in written.err


class Terminal(io.TextIOWrapper):
    @override
    def isatty(self) -> bool:
        return True


@pytest.mark.requirement("KEPT-002")
def test_the_command_writes_no_archive_to_a_terminal(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    screen = io.BytesIO()
    monkeypatch.setattr(sys, "stdout", Terminal(screen))

    with pytest.raises(SystemExit) as ended:
        _ = cli.main(["export-kept"])

    assert ended.value.code == 2
    assert screen.getvalue() == b""
    assert "| tar -x" in capsys.readouterr().err


@pytest.mark.requirement("KEPT-002")
@pytest.mark.parametrize(
    "arguments", [["--day", "yesterday"], ["--page", "twelve"], ["--session", "owls"]]
)
def test_the_command_refuses_what_is_no_day_page_or_identifier(
    arguments: Sequence[str], capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as ended:
        _ = cli.main(["export-kept", *arguments])

    assert ended.value.code == 2
    assert arguments[0] in capsys.readouterr().err


@pytest.mark.requirement("KEPT-002", "PRIV-006")
async def test_an_assessment_is_written_with_what_the_dictionary_said(wiring: Wiring) -> None:
    models = ScriptedRawAnswerModels(assessment_answers=[raw()])
    models.pages = pages(12, "The owl sat.")
    dictionary = ScriptedDictionary({"quondam": DictionaryEntry("# Former.", ("a source",))})
    wiring = replace(wiring, keeping=Keeping(RetentionPeriod(7), models), dictionary=dictionary)
    reader = await account(wiring, "Owlet")
    book = await wiring.books.add(reader, "Three Owls", "en", None)
    assert isinstance(book, Book)
    _ = await wiring.reading.start(reader, OWL_SESSION, book.id, START, ["vocabulary"])
    _ = await wiring.reading.stop(reader, OWL_SESSION, START + timedelta(minutes=20))
    await scan(wiring, reader, OWL_SESSION, OWL_SCAN, OWL_PHOTO)
    named: list[tuple[str, Way]] = [("quondam", "typed"), ("fardel", "typed")]
    _ = await wiring.reading.complete_without_summary(
        reader, OWL_SESSION, START + timedelta(minutes=25), named
    )
    assert await wiring.reading.pages_complete(reader, OWL_SESSION, "en") is None
    assert await wiring.assessment.assess_next()

    # A word that no page holds finds its reading session too.
    status, files = await exported(wiring.kept, Wanted(word="quondam"))

    assert status == 0
    written = AboutLookup.model_validate_json(files[f"{OWL_FOLDER}/assessment-1.json"])
    assert sorted(written.dictionary, key=lambda each: each.word) == [
        Said(word="fardel", held=False),
        Said(word="quondam", held=True, text="# Former.", sources=["a source"]),
    ]


@pytest.mark.requirement("KEPT-002")
async def test_the_whole_way_from_a_photo_to_the_archive(wiring: Wiring) -> None:
    app = add_word_finders(
        build_app(FixedProvider(), FixedRecogniser(), FixedPageReader()),
        FixedHardWordFinder(),
        FixedUnderlineFinder(),
    )
    limit = timedelta(seconds=5)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://worker.test") as worker:
        models = HttpRawAnswerModels(worker, limit, limit, limit)
        wiring = replace(
            wiring,
            page_reader=HttpPageReader(worker, limit),
            underline_finder=HttpUnderlineFinder(worker, limit),
            assessor=HttpAssessor(worker, limit),
            keeping=Keeping(RetentionPeriod(7), models),
        )
        reader = await account(wiring, "Owlet")
        book = await wiring.books.add(reader, "Three Owls", "en", None)
        assert isinstance(book, Book)
        _ = await wiring.reading.start(reader, OWL_SESSION, book.id, START, ["vocabulary"])
        _ = await wiring.reading.stop(reader, OWL_SESSION, START + timedelta(minutes=20))
        scanned = await wiring.reading.scan(reader, OWL_SESSION, OWL_SCAN, OWL_PHOTO, START)
        assert isinstance(scanned, Scan)
        _ = await wiring.reading.complete_without_summary(
            reader, OWL_SESSION, START + timedelta(minutes=25), [("cheese", "typed")]
        )
        assert await wiring.reading.pages_complete(reader, OWL_SESSION, "en") is None
        assert await wiring.assessment.assess_next()

        _, files = await exported(wiring.kept, Wanted())

    photo = f"{OWL_FOLDER}/01-{OWL_SCAN}"
    assert files[f"{photo}.jpg"] == OWL_PHOTO
    assert json.loads(files[f"{photo}.page_reading-1.txt"])["pages"]
    assert "words" in json.loads(files[f"{photo}.underlines-1.txt"])
    assert json.loads(files[f"{OWL_FOLDER}/assessment-1.txt"])["basic_questions"]
    assert json.loads(files[f"{OWL_FOLDER}/assessment-1.json"])["own_language"] == "en"
