"""A book catalogue on Open Library, reached over HTTP.

The catalogue learns the text of a search and the identifiers that it gave,
and nothing else (PRIV-004): the request holds no header of the project and
no contact detail, and a log line holds no address.
"""

import asyncio
import re
from collections.abc import Awaitable, Sequence
from dataclasses import dataclass
from datetime import timedelta
from typing import LiteralString, override

import httpx
from pydantic import BaseModel, TypeAdapter, ValidationError

from dogear_application.ports import Candidate, Catalogue, CatalogueRejection, CoverRejection
from dogear_domain.books import (
    AUTHOR_MAX_LENGTH,
    COVER_MAX_BYTES,
    PAGE_COUNT_MAX,
    Cover,
    SearchText,
    new_cover,
)
from dogear_domain.rejection import Rejected
from dogear_logs.events import get_logger

logger = get_logger(__name__)

# One limit for a whole question, however many requests it takes.
TIME_LIMIT = timedelta(seconds=10)
MAX_REDIRECTS = 3
# The hosts that hold covers, each with its subdomains. A redirect to another
# host would let the catalogue choose what the core server contacts.
COVER_HOSTS = ("openlibrary.org", "archive.org")
MOST_CANDIDATES = 5
# How many editions of a work, next to the matching one, are asked for a page count.
MOST_EDITIONS = 12
MOST_OTHER_PAGE_COUNTS = 4
SEARCH_URL = "https://openlibrary.org/search.json"
DETAILS_URL = "https://openlibrary.org/api/books"
COVER_URL = "https://covers.openlibrary.org/b/id/{}-M.jpg"
SEARCH_FIELDS = (
    "key,title,author_name,cover_i,edition_key,"
    "editions,editions.key,editions.title,editions.language,editions.cover_i"
)
COVER_ID_MAX_DIGITS = 12
NOT_FOUND = 404
ISO_639_2_LENGTH = 3
# Languages come as MARC codes. These four differ from the ISO 639-1 code that
# the app records; another three-letter code is an ISO 639-2 code as it is.
LANGUAGES = {"dut": "nl", "eng": "en", "fre": "fr", "ger": "de"}
NOT_A_LANGUAGE = frozenset({"und", "mul", "zxx"})
ISBN = re.compile(r"\d{13}|\d{9}[\dXx]")
# The catalogue reads these signs as commands of its query language, and a
# hyphen too unless it is inside a word.
COMMAND_SIGNS = re.compile(r"""[+&|!(){}\[\]^"~*?:\\/]|(?<!\w)-|-(?!\w)""")
# The catalogue refuses a shorter query.
QUERY_MIN_LENGTH = 3
EDITION_KEY = re.compile(r"/books/(OL\d+M)")
OLID = re.compile(r"OL\d+M")


class Edition(BaseModel):
    key: str
    title: str | None = None
    cover_i: int | None = None
    language: list[str] | None = None


class Editions(BaseModel):
    docs: list[Edition] = []


class Work(BaseModel):
    key: str
    title: str
    author_name: list[str] | None = None
    cover_i: int | None = None
    edition_key: list[str] = []
    editions: Editions | None = None


class Search(BaseModel):
    docs: list[Work]


class NamedLanguage(BaseModel):
    key: str


class Details(BaseModel):
    number_of_pages: int | None = None
    languages: list[NamedLanguage] = []


class Described(BaseModel):
    details: Details | None = None


DESCRIBED = TypeAdapter(dict[str, Described])


class RefusedError(Exception):
    """The catalogue answered with a status that is no success."""

    status: int

    def __init__(self, status: int) -> None:
        super().__init__(status)
        self.status = status


@dataclass(frozen=True, slots=True)
class Printing:
    """What a page count choice needs of an edition."""

    language: str | None
    page_count: int | None


def new_client(transport: httpx.AsyncBaseTransport | None = None) -> httpx.AsyncClient:
    """A client with no header of the project. It follows no redirect by itself."""
    return httpx.AsyncClient(transport=transport, timeout=TIME_LIMIT.total_seconds())


def unavailable(
    reason: LiteralString, error: BaseException | None = None, status: int | None = None
) -> Rejected[CatalogueRejection]:
    """An outage: nothing here holds the text of a search or an address."""
    logger.warning("book_catalogue_gave_no_answer", reason=reason, status=status, cause=error)
    return Rejected("book_catalogue_unavailable")


async def answer_of[T](question: Awaitable[T], deadline: float) -> T | Rejected[CatalogueRejection]:
    """The answer to a question that the catalogue gives before the deadline, or the outage."""
    try:
        async with asyncio.timeout_at(deadline):
            return await question
    except (TimeoutError, httpx.TimeoutException) as error:
        return unavailable("timeout", error)
    except RefusedError as error:
        return unavailable("status", error, error.status)
    except httpx.HTTPError as error:
        return unavailable("unreachable", error)
    except ValidationError as error:
        return unavailable("answer_unreadable", error)


def language_of(codes: Sequence[str] | None) -> str | None:
    """The language of an edition, when it names exactly one."""
    if codes is None or len(codes) != 1:
        return None
    code = codes[0].lower()
    if code in NOT_A_LANGUAGE:
        return None
    if code in LANGUAGES:
        return LANGUAGES[code]
    return code if len(code) == ISO_639_2_LENGTH and code.isascii() and code.isalpha() else None


def cover_id_of(*numbers: int | None) -> str | None:
    """The first cover that exists. An identifier below 1 means no cover."""
    for number in numbers:
        if number is not None and number > 0:
            return str(number)
    return None


def page_count_of(number: int | None) -> int | None:
    return number if number is not None and 1 <= number <= PAGE_COUNT_MAX else None


def query_of(text: SearchText) -> str | None:
    """The query for a text, or none when the text holds no word.

    The words are in lower case, because the catalogue reads AND, OR and NOT
    in capitals as commands.
    """
    compact = text.replace(" ", "").replace("-", "")
    if ISBN.fullmatch(compact):
        return f"isbn:{compact}"
    words = " ".join(COMMAND_SIGNS.sub(" ", text).lower().split())
    if not words:
        return None
    return words if len(words) >= QUERY_MIN_LENGTH else f"title:{words}"


def matching_edition(work: Work) -> Edition | None:
    return work.editions.docs[0] if work.editions and work.editions.docs else None


def olid_of(edition: Edition | None) -> str | None:
    found = None if edition is None else EDITION_KEY.fullmatch(edition.key)
    return None if found is None else found.group(1)


def olids_of(work: Work) -> list[str]:
    """The matching edition first, then a few others."""
    matching = olid_of(matching_edition(work))
    others = [olid for olid in work.edition_key if olid != matching and OLID.fullmatch(olid)]
    return [*([] if matching is None else [matching]), *others[:MOST_EDITIONS]]


def other_page_counts(
    work: Work, language: str | None, page_count: int | None, printings: dict[str, Printing]
) -> tuple[int, ...]:
    """The page counts of other editions in the language of the matching one.

    A translation differs in its page count, so an unknown language gives none.
    """
    if language is None:
        return ()
    counts = [
        printing.page_count
        for olid in olids_of(work)
        if (printing := printings.get(olid)) is not None
        and printing.language == language
        and printing.page_count is not None
        and printing.page_count != page_count
    ]
    return tuple(dict.fromkeys(counts))[:MOST_OTHER_PAGE_COUNTS]


def candidate_of(work: Work, printings: dict[str, Printing]) -> Candidate:
    edition = matching_edition(work)
    olid = olid_of(edition)
    printing = None if olid is None else printings.get(olid)
    page_count = None if printing is None else printing.page_count
    language = language_of(edition.language if edition else None)
    author = ", ".join(work.author_name) if work.author_name else None
    return Candidate(
        title=(edition.title if edition and edition.title else work.title).strip(),
        author=author if author and len(author) <= AUTHOR_MAX_LENGTH else None,
        language=language,
        page_count=page_count,
        other_page_counts=other_page_counts(work, language, page_count, printings),
        cover_id=cover_id_of(edition.cover_i if edition else None, work.cover_i),
    )


def holds_covers(url: httpx.URL) -> bool:
    """Whether a redirect to the address stays with the services that hold the covers."""
    return (
        url.scheme == "https"
        and url.port is None
        and any(url.host == host or url.host.endswith(f".{host}") for host in COVER_HOSTS)
    )


async def cover_in(response: httpx.Response) -> Cover | Rejected[CoverRejection]:
    if response.status_code == NOT_FOUND:
        return Rejected("book_cover_unknown")
    if not response.is_success:
        raise RefusedError(response.status_code)
    data = bytearray()
    async for chunk in response.aiter_bytes():
        data += chunk
        if len(data) > COVER_MAX_BYTES:
            return unavailable("cover_too_large")
    cover = new_cover(bytes(data))
    if isinstance(cover, Rejected):
        return unavailable("cover_not_a_jpeg")
    return cover


@dataclass(frozen=True, slots=True)
class OpenLibraryCatalogue(Catalogue):
    """The time limit holds for a whole question; the client's timeout holds for each phase."""

    client: httpx.AsyncClient
    time_limit: timedelta = TIME_LIMIT

    def deadline(self) -> float:
        return asyncio.get_running_loop().time() + self.time_limit.total_seconds()

    @override
    async def search(self, text: SearchText) -> Sequence[Candidate] | Rejected[CatalogueRejection]:
        query = query_of(text)
        if query is None:
            return []
        deadline = self.deadline()
        works = await answer_of(self.works(query), deadline)
        if isinstance(works, Rejected):
            return works
        olids = [olid for work in works for olid in olids_of(work)]
        # A person types a page count that is missing, so its outage hides no book.
        printings = await answer_of(self.printings(olids), deadline) if olids else {}
        known = {} if isinstance(printings, Rejected) else printings
        return [candidate_of(work, known) for work in works]

    async def works(self, query: str) -> list[Work]:
        params = {"q": query, "limit": str(MOST_CANDIDATES), "fields": SEARCH_FIELDS}
        response = await self.client.get(SEARCH_URL, params=params)
        if not response.is_success:
            raise RefusedError(response.status_code)
        found = Search.model_validate_json(response.content).docs
        return [work for work in found if work.title.strip()][:MOST_CANDIDATES]

    async def printings(self, olids: list[str]) -> dict[str, Printing]:
        """One request asks for all editions of all works."""
        params = {
            "bibkeys": ",".join(f"OLID:{olid}" for olid in olids),
            "format": "json",
            "jscmd": "details",
        }
        response = await self.client.get(DETAILS_URL, params=params)
        if not response.is_success:
            raise RefusedError(response.status_code)
        described = DESCRIBED.validate_json(response.content)
        return {
            key.removeprefix("OLID:"): Printing(
                language=language_of(
                    [language.key.rpartition("/")[2] for language in details.languages]
                ),
                page_count=page_count_of(details.number_of_pages),
            )
            for key, entry in described.items()
            if (details := entry.details) is not None
        }

    @override
    async def cover(self, cover_id: str) -> Cover | Rejected[CoverRejection]:
        # Only an identifier that the catalogue gave goes into an address.
        if not (cover_id.isascii() and cover_id.isdecimal()) or len(cover_id) > COVER_ID_MAX_DIGITS:
            return Rejected("book_cover_unknown")
        return await answer_of(self.picture(cover_id), self.deadline())

    async def picture(self, cover_id: str) -> Cover | Rejected[CoverRejection]:
        request = self.client.build_request(
            "GET", COVER_URL.format(cover_id), params={"default": "false"}
        )
        for _ in range(MAX_REDIRECTS + 1):
            response = await self.client.send(request, stream=True)
            try:
                if response.next_request is None:
                    return await cover_in(response)
                request = response.next_request
            finally:
                await response.aclose()
            if not holds_covers(request.url):
                return unavailable("redirect_to_another_service")
        return unavailable("too_many_redirects")
