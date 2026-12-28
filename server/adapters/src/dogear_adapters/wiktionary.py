"""A dictionary on Wiktionary, reached over HTTP through the Action API of MediaWiki.

Each word is looked up in the edition of its own language. The dictionary
learns words of at most four words without a digit, their language, base forms
that it named itself and the contact of the instance, and nothing else
(PRIV-010): no cookie is kept, no redirect is followed, and a log line holds no
word and no address. The text of a page is under CC BY-SA 4.0, so an entry
keeps the permanent address of each page that it comes from.
"""

import asyncio
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import timedelta
from http import HTTPStatus
from http.cookiejar import CookieJar, DefaultCookiePolicy
from typing import LiteralString, override

import httpx
from pydantic import BaseModel, Field, ValidationError

from dogear_application.ports import Dictionary, DictionaryEntry, DictionaryRejection
from dogear_domain.language import Language
from dogear_domain.rejection import Rejected
from dogear_domain.words import looked_up_as
from dogear_logs.events import get_logger
from dogear_worker_contract.assessment import ENTRY_MAX_LENGTH

logger = get_logger(__name__)

# How a page is read. A change takes a new version, so no older answer is taken.
NAME = "wiktionary-1"
CLIENT_NAME = "dogear/1"
# One limit for both requests of a lookup.
TIME_LIMIT = timedelta(seconds=10)
# The API takes 50 titles in a request, and each word has two spellings.
MOST_WORDS = 25
MOST_BYTES = 10 * 1024 * 1024

# The headings of a part of speech: of the Dutch edition as templates, of the English as text.
DUTCH_HEADING = re.compile(
    r"\{\{-(?:noun|verb|adjc|adj|adverb|pronom|pronoun|prep|conj|interj|num|art|name|prov|"
    r"phrase|idiom|abbr|part)[a-z-]*-[|}]"
)
ENGLISH_HEADING = re.compile(
    r"={3,}\s*(?:Noun|Proper noun|Verb|Adjective|Adverb|Pronoun|Preposition|Conjunction|"
    r"Interjection|Numeral|Determiner|Article|Particle|Phrase|Prepositional phrase|Proverb|"
    r"Idiom|Contraction)\s*={3,}"
)
# A definition: a line of a list by numbers that is no example and no quotation.
DEFINITION = re.compile(r"#+(?![#*:])(.*)")
# A template for a form of the Dutch edition, with the base form as its first argument.
DUTCH_FORM = re.compile(
    r"(?:noun-pl|noun-dim|noun-dim-pl|oudeschrijfwijze|[^|{}]*(?:noun|adjc|adverb|verb)-form|"
    r"(?:1ps|2ps|tps|aanv-w|onv-d|volt-d|ott-|ovt-)[^|{}]*)"
)
ENGLISH_FORM = re.compile(r".+ of")
TEMPLATE = re.compile(r"\{\{([^{}]*)\}\}")
LINK = re.compile(r"\[\[(?:[^\[\]|]*\|)?([^\[\]|]*)\]\]")
COMMENTS = re.compile(r"<!--.*?(?:-->|\Z)", re.DOTALL)
REFERENCES = re.compile(r"<ref\b[^<>]*/>|<ref\b[^<>]*>.*?</ref\s*>", re.DOTALL | re.IGNORECASE)
TAGS = re.compile(r"<[^<>]*>")
# The English edition writes a label inside a list of labels as <<label>>.
LABEL_MARKS = re.compile(r"<<|>>")
ANGLE_BRACKETS = str.maketrans("", "", "<>")


@dataclass(frozen=True, slots=True)
class Edition:
    """How one edition of Wiktionary writes the words of its own language."""

    host: str
    # The line that starts the section of its language.
    section: re.Pattern[str]
    # A line that starts the section of a language.
    language: re.Pattern[str]
    heading: re.Pattern[str]
    # A template that names a base form, by its name.
    form: re.Pattern[str]
    # The place of the base form among the arguments without a name, counted from 0.
    base_place: int
    # Whether a line that starts with such a template is taken too.
    takes_form_lines: bool


EDITIONS: Mapping[Language, Edition] = {
    Language("nl"): Edition(
        host="nl.wiktionary.org",
        section=re.compile(r"\{\{=\s*nld\s*=\}\}|==\s*Nederlands\s*=="),
        language=re.compile(r"\{\{=\s*[a-z-]+\s*=\}\}|==[^=].*=="),
        heading=DUTCH_HEADING,
        form=DUTCH_FORM,
        base_place=0,
        takes_form_lines=True,
    ),
    Language("en"): Edition(
        host="en.wiktionary.org",
        section=re.compile(r"==\s*English\s*=="),
        language=re.compile(r"==[^=].*=="),
        heading=ENGLISH_HEADING,
        form=ENGLISH_FORM,
        # The first argument names the language.
        base_place=1,
        takes_form_lines=False,
    ),
}


def section_of(edition: Edition, content: str) -> list[str]:
    """The lines of the section of the language, without tags, comments and references."""
    marked = REFERENCES.sub("", COMMENTS.sub("", content))
    plain = TAGS.sub("", LABEL_MARKS.sub("", marked))
    lines = [line.strip() for line in plain.translate(ANGLE_BRACKETS).splitlines()]
    start = next((at for at, line in enumerate(lines) if edition.section.fullmatch(line)), None)
    if start is None:
        return []
    section: list[str] = []
    for line in lines[start + 1 :]:
        if edition.language.fullmatch(line):
            break
        section.append(line)
    return section


def base_form_in(edition: Edition, line: str) -> str | None:
    """The base form that a template of the line names, if one does."""
    for template in TEMPLATE.finditer(LINK.sub(r"\1", line)):
        name, *arguments = (part.strip() for part in template[1].split("|"))
        placed = [argument for argument in arguments if "=" not in argument]
        if edition.form.fullmatch(name) and len(placed) > edition.base_place:
            return placed[edition.base_place] or None
    return None


@dataclass(frozen=True, slots=True)
class Reading:
    """What one page says of a word of its language."""

    lines: Sequence[str]
    base_form: str | None
    revision: int


def reading_of(edition: Edition, content: str, revision: int) -> Reading | None:
    """The headings and definitions of a page, or None where it defines nothing."""
    lines: list[str] = []
    base_form: str | None = None
    defines = False
    for line in section_of(edition, content):
        definition = DEFINITION.fullmatch(line)
        is_form = (
            edition.takes_form_lines
            and line.startswith("{{")
            and base_form_in(edition, line) is not None
        )
        if (definition is not None and definition[1].strip()) or is_form:
            defines = True
            base_form = base_form or base_form_in(edition, line)
            lines.append(line)
        elif edition.heading.match(line):
            lines.append(line)
    return Reading(lines, base_form, revision) if defines else None


def whole_lines(lines: Sequence[str]) -> str:
    """The first lines that fit in an entry, each as a whole."""
    text = ""
    for line in lines:
        longer = f"{text}\n{line}" if text else line
        if len(longer) > ENTRY_MAX_LENGTH:
            break
        text = longer
    return text


class Slot(BaseModel):
    content: str | None = None


class Slots(BaseModel):
    main: Slot


class Revision(BaseModel):
    revid: int
    slots: Slots


class Page(BaseModel):
    title: str
    missing: bool = False
    invalid: bool = False
    revisions: list[Revision] = []


class Renaming(BaseModel):
    source: str = Field(alias="from")
    to: str


class Query(BaseModel):
    normalized: list[Renaming] = []
    redirects: list[Renaming] = []
    pages: list[Page] = []


class Answer(BaseModel):
    query: Query | None = None
    error: dict[str, object] | None = None


class OutageError(Exception):
    """The dictionary gave no answer that can be used."""

    def __init__(self, reason: LiteralString, status: int | None = None) -> None:
        super().__init__(reason)
        self.reason: LiteralString = reason
        self.status: int | None = status


def spellings_of(word: str) -> tuple[str, ...]:
    """The word and the word with a capital, the first of them the one that goes first."""
    capital = word[0].upper() + word[1:]
    return (word,) if capital == word else (word, capital)


def readings_of(edition: Edition, words: Sequence[str], query: Query) -> Mapping[str, Reading]:
    """What the pages of an answer say of each of these words, where one says something."""
    normalized = {each.source: each.to for each in query.normalized}
    redirects = {each.source: each.to for each in query.redirects}
    pages = {page.title: page for page in query.pages}
    found: dict[str, Reading] = {}
    for word in words:
        for spelling in spellings_of(word):
            title = normalized.get(spelling, spelling)
            page = pages.get(redirects.get(title, title))
            if page is None or page.missing or page.invalid:
                continue
            revision = page.revisions[0] if page.revisions else None
            if revision is None or revision.slots.main.content is None:
                raise OutageError("page_without_content")
            reading = reading_of(edition, revision.slots.main.content, revision.revid)
            if reading is not None:
                found[word] = reading
                break
    return found


def entry_of(edition: Edition, readings: Sequence[Reading]) -> DictionaryEntry | None:
    """The lines of these pages as one entry, or None where not one line fits."""
    text = whole_lines([line for reading in readings for line in reading.lines])
    sources = tuple(
        f"https://{edition.host}/w/index.php?oldid={each.revision}" for each in readings
    )
    return DictionaryEntry(text, sources) if text else None


def new_client(
    contact: str | None, transport: httpx.AsyncBaseTransport | None = None
) -> httpx.AsyncClient:
    """A client that names itself and its contact, keeps no cookie and follows no redirect.

    It has no header of the project beside its name.
    """
    agent = CLIENT_NAME if contact is None else f"{CLIENT_NAME} ({contact})"
    return httpx.AsyncClient(
        transport=transport,
        timeout=TIME_LIMIT.total_seconds(),
        follow_redirects=False,
        cookies=CookieJar(policy=DefaultCookiePolicy(allowed_domains=[])),
        headers={"User-Agent": agent},
    )


def _unavailable(
    reason: LiteralString, error: BaseException | None = None, status: int | None = None
) -> Rejected[DictionaryRejection]:
    """An outage. A refusal of the request itself lasts until a person repairs it."""
    refused = (
        status is not None
        and HTTPStatus.BAD_REQUEST <= status < HTTPStatus.INTERNAL_SERVER_ERROR
        and status != HTTPStatus.TOO_MANY_REQUESTS
    )
    write = logger.error if refused else logger.warning
    write("dictionary_gave_no_answer", reason=reason, status=status, cause=error)
    return Rejected("dictionary_unavailable")


@dataclass(frozen=True, slots=True)
class WiktionaryDictionary(Dictionary):
    """The time limit holds for a whole lookup; the client's timeout holds for each phase."""

    client: httpx.AsyncClient
    time_limit: timedelta = TIME_LIMIT

    @property
    @override
    def name(self) -> str:
        return NAME

    @property
    @override
    def languages(self) -> frozenset[Language]:
        return frozenset(EDITIONS)

    @override
    async def look_up(
        self, language: Language, words: Sequence[str]
    ) -> Mapping[str, DictionaryEntry] | Rejected[DictionaryRejection]:
        if len(words) > MOST_WORDS:
            raise ValueError(f"one request takes at most {MOST_WORDS} words")
        try:
            async with asyncio.timeout(self.time_limit.total_seconds()):
                return await self._entries(EDITIONS[language], words)
        except (TimeoutError, httpx.TimeoutException) as error:
            return _unavailable("timeout", error)
        except httpx.HTTPError as error:
            return _unavailable("unreachable", error)
        except ValidationError as error:
            return _unavailable("answer_unreadable", error)
        except OutageError as error:
            return _unavailable(error.reason, status=error.status)

    async def _entries(
        self, edition: Edition, words: Sequence[str]
    ) -> Mapping[str, DictionaryEntry]:
        terms = {word: term for word in words if (term := looked_up_as(word)) is not None}
        readings = await self._readings(edition, list(dict.fromkeys(terms.values())))
        base_forms = {
            term: base
            for term, reading in readings.items()
            if reading.base_form is not None
            and (base := looked_up_as(reading.base_form)) is not None
            and base != term
        }
        bases = await self._readings(edition, list(dict.fromkeys(base_forms.values())))
        found: dict[str, DictionaryEntry] = {}
        for word, term in terms.items():
            reading = readings.get(term)
            if reading is None:
                continue
            base = bases.get(base_forms.get(term, ""))
            entry = entry_of(edition, [reading] if base is None else [reading, base])
            if entry is not None:
                found[word] = entry
        return found

    async def _readings(self, edition: Edition, words: Sequence[str]) -> Mapping[str, Reading]:
        """One request for all these words, and none for no word."""
        if not words:
            return {}
        params = {
            "action": "query",
            "prop": "revisions",
            "rvprop": "ids|content",
            "rvslots": "main",
            "redirects": "1",
            "format": "json",
            "formatversion": "2",
            "titles": "|".join(spelling for word in words for spelling in spellings_of(word)),
        }
        url = f"https://{edition.host}/w/api.php"
        async with self.client.stream("GET", url, params=params) as response:
            if response.status_code != HTTPStatus.OK:
                raise OutageError("status", response.status_code)
            content = bytearray()
            async for chunk in response.aiter_bytes():
                content += chunk
                if len(content) > MOST_BYTES:
                    raise OutageError("answer_too_large")
        answer = Answer.model_validate_json(bytes(content))
        if answer.error is not None or answer.query is None:
            raise OutageError("error")
        return readings_of(edition, words, answer.query)
