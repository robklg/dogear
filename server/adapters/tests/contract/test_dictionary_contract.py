"""What every implementation of the storage of dictionary answers does."""

from datetime import UTC, datetime, timedelta

import pytest

from dogear_adapters.fakes import MemoryDatabase
from dogear_adapters.postgres.storage import PostgresDatabase
from dogear_application.ports import Database, DictionaryEntry
from dogear_domain.language import Language

NOW = datetime(2026, 3, 14, 16, 0, tzinfo=UTC)
SECOND = timedelta(seconds=1)
BEFORE = NOW - SECOND
EN = Language("en")
NL = Language("nl")
MORSEL = DictionaryEntry(
    "===Noun===\n# A small piece.", ("https://en.wiktionary.org/w/index.php?oldid=1",)
)
HAP = DictionaryEntry("# een beetje eten", ())
NAME = "wiktionary-1"


async def store(
    database: Database,
    answers: dict[str, DictionaryEntry | None],
    *,
    name: str = NAME,
    language: Language = EN,
    at: datetime = NOW,
) -> None:
    async with database.begin() as work:
        await work.dictionary_entries.store(name, language, answers, at)


async def found(
    database: Database,
    words: list[str],
    *,
    name: str = NAME,
    language: Language = EN,
    since: datetime = BEFORE,
) -> dict[str, DictionaryEntry | None]:
    async with database.begin() as work:
        return dict(await work.dictionary_entries.of(name, language, words, since))


class DictionaryContract:
    """The tests. A subclass supplies the ``database`` fixture."""

    @pytest.mark.requirement("WORD-020")
    async def test_an_answer_is_read_back_also_where_the_word_is_not_held(
        self, database: Database
    ) -> None:
        await store(database, {"morsel": MORSEL, "quondam": None})

        assert await found(database, ["morsel", "quondam", "fardel"]) == {
            "morsel": MORSEL,
            "quondam": None,
        }
        assert await found(database, []) == {}

    @pytest.mark.requirement("WORD-020")
    async def test_a_newer_answer_replaces_the_older_one(self, database: Database) -> None:
        await store(database, {"morsel": MORSEL}, at=NOW - timedelta(days=1))

        await store(database, {"morsel": None})

        assert await found(database, ["morsel"]) == {"morsel": None}

    @pytest.mark.requirement("WORD-020")
    async def test_an_answer_of_the_moment_since_or_before_it_is_not_given(
        self, database: Database
    ) -> None:
        await store(database, {"morsel": MORSEL})

        assert await found(database, ["morsel"], since=NOW) == {}
        assert await found(database, ["morsel"], since=NOW - SECOND) == {"morsel": MORSEL}

    @pytest.mark.requirement("WORD-020")
    async def test_each_language_and_dictionary_has_its_own_answer(
        self, database: Database
    ) -> None:
        await store(database, {"hap": MORSEL})
        await store(database, {"hap": HAP}, language=NL)
        await store(database, {"hap": None}, name="other-1")

        assert await found(database, ["hap"]) == {"hap": MORSEL}
        assert await found(database, ["hap"], language=NL) == {"hap": HAP}
        assert await found(database, ["hap"], name="other-1") == {"hap": None}

    @pytest.mark.requirement("PRIV-011")
    async def test_answers_of_a_moment_and_older_go_whatever_their_dictionary(
        self, database: Database
    ) -> None:
        await store(database, {"old": MORSEL}, at=NOW - SECOND)
        await store(database, {"edge": MORSEL}, name="other-1")
        await store(database, {"new": MORSEL}, at=NOW + SECOND)

        async with database.begin() as work:
            await work.dictionary_entries.forget_before(NOW)

        long_ago = NOW - timedelta(days=365)
        assert await found(database, ["old", "new"], since=long_ago) == {"new": MORSEL}
        assert await found(database, ["edge"], name="other-1", since=long_ago) == {}

    @pytest.mark.requirement("PRIV-011")
    async def test_all_answers_go(self, database: Database) -> None:
        await store(database, {"morsel": MORSEL})
        await store(database, {"hap": HAP}, name="other-1", language=NL)

        async with database.begin() as work:
            await work.dictionary_entries.forget_all()

        assert await found(database, ["morsel"]) == {}
        assert await found(database, ["hap"], name="other-1", language=NL) == {}


class TestMemoryDictionaryEntries(DictionaryContract):
    @pytest.fixture
    def database(self) -> Database:
        return MemoryDatabase()


class TestPostgresDictionaryEntries(DictionaryContract):
    @pytest.fixture
    def database(self, postgres: PostgresDatabase) -> Database:
        return postgres
