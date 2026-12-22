"""A book catalogue on Google Books, reached over HTTP.

It serves as the fallback of the main catalogue. The catalogue learns the
text of a search, its language, author and page, the identifier of a cover
that it gave, and the key of the instance, and nothing else (PRIV-004): the
request holds no header of the project and no contact detail, and a log line
holds no address, no key and no text.
"""

import asyncio
import re
from dataclasses import dataclass
from datetime import timedelta
from typing import override

import httpx
from pydantic import BaseModel, Field

from dogear_adapters.open_library import (
    COMMAND_SIGNS,
    ISBN,
    MAX_REDIRECTS,
    MOST_CANDIDATES,
    TIME_LIMIT,
    RefusedError,
    answer_of,
    cover_in,
    holds_covers,
    latest_year,
    new_client,
    page_count_of,
    unavailable,
)
from dogear_application.ports import (
    Candidate,
    CandidatePage,
    Catalogue,
    CatalogueRejection,
    CoverRejection,
)
from dogear_domain.books import AUTHOR_MAX_LENGTH, Cover, Search, publisher_of, year_of
from dogear_domain.language import Language, parse_language
from dogear_domain.rejection import Rejected

__all__ = ["TIME_LIMIT", "GoogleBooksCatalogue", "new_client"]

SEARCH_URL = "https://www.googleapis.com/books/v1/volumes"
COVER_URL = "https://books.google.com/books/content"
COVER_HOSTS = ("books.google.com", "books.googleusercontent.com")
# A cover of this catalogue starts with this prefix, so that the core server
# knows which catalogue holds it.
COVER_PREFIX = "gb-"
VOLUME_ID = re.compile(r"[A-Za-z0-9_-]{1,32}")


class ImageLinks(BaseModel):
    thumbnail: str | None = None


class VolumeInfo(BaseModel):
    title: str | None = None
    authors: list[str] = []
    language: str | None = None
    page_count: int | None = Field(default=None, alias="pageCount")
    image_links: ImageLinks | None = Field(default=None, alias="imageLinks")
    publisher: str | None = None
    published_date: str | None = Field(default=None, alias="publishedDate")


class Volume(BaseModel):
    volume_info: VolumeInfo = Field(alias="volumeInfo")


class Found(BaseModel):
    items: list[Volume] = []
    total: int = Field(default=0, alias="totalItems")


def query_of(search: Search) -> str | None:
    """The query for a search, or none when the text holds no word."""
    compact = search.text.replace(" ", "").replace("-", "")
    if ISBN.fullmatch(compact):
        query = f"isbn:{compact}"
    else:
        words = " ".join(COMMAND_SIGNS.sub(" ", search.text).split())
        if not words:
            return None
        query = words
    author = " ".join(COMMAND_SIGNS.sub(" ", search.author or "").split())
    return f'{query} inauthor:"{author}"' if author else query


def params_of(search: Search, key: str) -> dict[str, str] | None:
    query = query_of(search)
    if query is None:
        return None
    params = {
        "q": query,
        "startIndex": str((search.page - 1) * MOST_CANDIDATES),
        "maxResults": str(MOST_CANDIDATES),
        "key": key,
    }
    if search.language is not None:
        params["langRestrict"] = search.language
    return params


def cover_id_of(thumbnail: str | None) -> str | None:
    """The identifier in the address of a thumbnail, when the address is the catalogue's."""
    if thumbnail is None:
        return None
    url = httpx.URL(thumbnail)
    if not holds_covers(url.copy_with(scheme="https", port=None), COVER_HOSTS):
        return None
    identifiers = url.params.get_list("id")
    if len(identifiers) != 1 or not VOLUME_ID.fullmatch(identifiers[0]):
        return None
    return f"{COVER_PREFIX}{identifiers[0]}"


def language_of(code: str | None) -> Language | None:
    """The catalogue gives a code of ISO 639-1. Anything else names no language."""
    parsed = None if code is None else parse_language(code.lower())
    return None if parsed is None or isinstance(parsed, Rejected) else parsed


def candidate_of(info: VolumeInfo) -> Candidate | None:
    title = (info.title or "").strip()
    if not title:
        return None
    names = tuple(name for name in info.authors if len(name) <= AUTHOR_MAX_LENGTH)
    author = ", ".join(info.authors)
    return Candidate(
        title=title,
        author=author if author and len(author) <= AUTHOR_MAX_LENGTH else None,
        authors=names,
        language=language_of(info.language),
        page_count=page_count_of(info.page_count),
        cover_id=cover_id_of(info.image_links.thumbnail if info.image_links else None),
        publisher=publisher_of(info.publisher),
        year=year_of(info.published_date, latest_year()),
    )


@dataclass(frozen=True, slots=True)
class GoogleBooksCatalogue(Catalogue):
    """The time limit holds for a whole question; the client's timeout holds for each phase."""

    client: httpx.AsyncClient
    key: str
    time_limit: timedelta = TIME_LIMIT

    def deadline(self) -> float:
        return asyncio.get_running_loop().time() + self.time_limit.total_seconds()

    @override
    async def search(self, search: Search) -> CandidatePage | Rejected[CatalogueRejection]:
        params = params_of(search, self.key)
        if params is None:
            return CandidatePage([], more=False)
        found = await answer_of(self.volumes(params), self.deadline())
        if isinstance(found, Rejected):
            return found
        candidates = [candidate_of(volume.volume_info) for volume in found.items]
        return CandidatePage(
            [candidate for candidate in candidates if candidate is not None][:MOST_CANDIDATES],
            more=found.total > search.page * MOST_CANDIDATES,
        )

    async def volumes(self, params: dict[str, str]) -> Found:
        response = await self.client.get(SEARCH_URL, params=params)
        if not response.is_success:
            raise RefusedError(response.status_code)
        return Found.model_validate_json(response.content)

    @override
    async def cover(self, cover_id: str) -> Cover | Rejected[CoverRejection]:
        # Only an identifier that the catalogue gave goes into an address.
        identifier = cover_id.removeprefix(COVER_PREFIX)
        if not cover_id.startswith(COVER_PREFIX) or not (
            identifier.isascii() and VOLUME_ID.fullmatch(identifier)
        ):
            return Rejected("book_cover_unknown")
        return await answer_of(self.picture(identifier), self.deadline())

    async def picture(self, identifier: str) -> Cover | Rejected[CoverRejection]:
        request = self.client.build_request(
            "GET",
            COVER_URL,
            params={"id": identifier, "printsec": "frontcover", "img": "1", "zoom": "1"},
        )
        for _ in range(MAX_REDIRECTS + 1):
            response = await self.client.send(request, stream=True)
            try:
                if response.next_request is None:
                    return await cover_in(response)
                request = response.next_request
            finally:
                await response.aclose()
            if not holds_covers(request.url, COVER_HOSTS):
                return unavailable("redirect_to_another_service")
        return unavailable("too_many_redirects")
