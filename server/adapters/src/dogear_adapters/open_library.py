"""A book catalogue on Open Library, reached over HTTP.

The catalogue learns the text of a search and the identifiers that it gave,
and nothing else (PRIV-004): the request holds no header of the project and
no contact detail, and a log line holds no address.
"""

import asyncio
import re
from collections.abc import Awaitable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import LiteralString, override

import httpx
from pydantic import BaseModel, Field, TypeAdapter, ValidationError

from dogear_application.ports import (
    Candidate,
    CandidatePage,
    Catalogue,
    CatalogueRejection,
    CoverRejection,
)
from dogear_domain.books import (
    AUTHOR_MAX_LENGTH,
    COVER_MAX_BYTES,
    PAGE_COUNT_MAX,
    Cover,
    Search,
    SearchText,
    new_cover,
    publisher_of,
    year_of,
)
from dogear_domain.language import Language, bibliographic_code_of, iso_639_1_of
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
COVER_URL = "https://covers.openlibrary.org/b/id/{}-L.jpg"
SEARCH_FIELDS = (
    "key,title,author_name,cover_i,edition_key,"
    "editions,editions.key,editions.title,editions.language,editions.cover_i"
)
COVER_ID_MAX_DIGITS = 12
NOT_FOUND = 404
# Languages come as ISO 639-2 codes. One without an ISO 639-1 code names no language.
ISBN = re.compile(r"\d{13}|\d{9}[\dXx]")
# The catalogue reads these signs as commands of its query language, and a
# hyphen too unless it is inside a word.
COMMAND_SIGNS = re.compile(r"""[+&|!(){}\[\]^"~*?:\\/]|(?<!\w)-|-(?!\w)""")
# The catalogue refuses a shorter query.
QUERY_MIN_LENGTH = 3
EDITION_KEY = re.compile(r"/books/(OL\d+M)")
OLID = re.compile(r"OL\d+M")
# The years of birth and death after a name, as "1826-1888" or "1826-".
# A name that the catalogue writes as "Family, Given" has two parts.
FAMILY_AND_GIVEN = 2
DATES = re.compile(r"[\d?\s.-]+")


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


class Found(BaseModel):
    """The catalogue gives its total as ``numFound`` and as ``num_found``."""

    docs: list[Work]
    num_found_camel: int | None = Field(default=None, alias="numFound")
    num_found: int | None = None

    @property
    def total(self) -> int:
        found = self.num_found_camel if self.num_found_camel is not None else self.num_found
        return found or 0


class NamedLanguage(BaseModel):
    key: str


class Details(BaseModel):
    number_of_pages: int | None = None
    languages: list[NamedLanguage] = []
    contributions: list[str] = []
    publishers: list[str] = []
    publish_date: str | None = None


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

    language: Language | None
    page_count: int | None
    translator: str | None = None
    publisher: str | None = None
    year: int | None = None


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


def language_of(codes: Sequence[str] | None) -> Language | None:
    """The language of an edition, when it names exactly one."""
    if codes is None or len(codes) != 1:
        return None
    return iso_639_1_of(codes[0].lower())


def cover_id_of(*numbers: int | None) -> str | None:
    """The first cover that exists. An identifier below 1 means no cover."""
    for number in numbers:
        if number is not None and number > 0:
            return str(number)
    return None


def page_count_of(number: int | None) -> int | None:
    return number if number is not None and 1 <= number <= PAGE_COUNT_MAX else None


def translator_of(contributions: Sequence[str]) -> str | None:
    """The first contribution that ends in "tr.", as a plain name.

    "Vosmaer, Carel, 1826-1888, tr." gives "Carel Vosmaer": the dates are left out and
    a name that the catalogue gives as "Family, Given" is turned round.
    """
    for contribution in contributions:
        if not contribution.strip().lower().endswith("tr."):
            continue
        parts = [part.strip() for part in contribution.strip()[:-3].split(",")]
        names = [part for part in parts if part and not DATES.fullmatch(part)]
        if not names:
            continue
        name = f"{names[1]} {names[0]}" if len(names) == FAMILY_AND_GIVEN else ", ".join(names)
        return name if len(name) <= AUTHOR_MAX_LENGTH else None
    return None


def first_publisher_of(names: Sequence[str]) -> str | None:
    """The first publisher that is not blank and within the bound."""
    return next((name for raw in names if (name := publisher_of(raw)) is not None), None)


def latest_year() -> int:
    """The latest year that an edition may name: the next one, for a book that is announced."""
    return datetime.now(tz=UTC).year + 1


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


def params_of(search: Search) -> dict[str, str] | None:
    """The parameters of a request, or none when the text holds no word.

    The catalogue learns the text, the language, the author and the page, and nothing else.
    """
    query = query_of(search.text)
    if query is None:
        return None
    params = {
        "q": query,
        "page": str(search.page),
        "limit": str(MOST_CANDIDATES),
        "fields": SEARCH_FIELDS,
    }
    if search.language is not None:
        params["q"] = f"{query} language:{bibliographic_code_of(search.language)}"
        params["lang"] = search.language
    if search.author is not None:
        params["author"] = search.author
    return params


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
    work: Work, language: Language | None, page_count: int | None, printings: dict[str, Printing]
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
    names = tuple(name for name in work.author_name or [] if len(name) <= AUTHOR_MAX_LENGTH)
    author = ", ".join(work.author_name) if work.author_name else None
    return Candidate(
        title=(edition.title if edition and edition.title else work.title).strip(),
        author=author if author and len(author) <= AUTHOR_MAX_LENGTH else None,
        authors=names,
        language=language,
        page_count=page_count,
        other_page_counts=other_page_counts(work, language, page_count, printings),
        cover_id=cover_id_of(edition.cover_i if edition else None, work.cover_i),
        translator=None if printing is None else printing.translator,
        publisher=None if printing is None else printing.publisher,
        year=None if printing is None else printing.year,
    )


def holds_covers(url: httpx.URL, hosts: Sequence[str] = COVER_HOSTS) -> bool:
    """Whether a redirect to the address stays with the services that hold the covers."""
    return (
        url.scheme == "https"
        and url.port is None
        and any(url.host == host or url.host.endswith(f".{host}") for host in hosts)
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
    async def search(self, search: Search) -> CandidatePage | Rejected[CatalogueRejection]:
        params = params_of(search)
        if params is None:
            return CandidatePage([], more=False)
        deadline = self.deadline()
        found = await answer_of(self.works(params), deadline)
        if isinstance(found, Rejected):
            return found
        works, total = found
        olids = [olid for work in works for olid in olids_of(work)]
        # A person types a page count that is missing, so its outage hides no book.
        printings = await answer_of(self.printings(olids), deadline) if olids else {}
        known = {} if isinstance(printings, Rejected) else printings
        return CandidatePage(
            [candidate_of(work, known) for work in works],
            more=total > search.page * MOST_CANDIDATES,
        )

    async def works(self, params: dict[str, str]) -> tuple[list[Work], int]:
        response = await self.client.get(SEARCH_URL, params=params)
        if not response.is_success:
            raise RefusedError(response.status_code)
        found = Found.model_validate_json(response.content)
        works = [work for work in found.docs if work.title.strip()][:MOST_CANDIDATES]
        return works, found.total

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
                translator=translator_of(details.contributions),
                publisher=first_publisher_of(details.publishers),
                year=year_of(details.publish_date, latest_year()),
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
