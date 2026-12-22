"""Finding, adding and listing the books of the household."""

from collections.abc import Sequence
from dataclasses import dataclass, replace

from dogear_application.ports import (
    CandidatePage,
    Catalogue,
    CatalogueRejection,
    Clock,
    CoverRejection,
    Database,
    Identifiers,
    Recogniser,
    RecogniserRejection,
)
from dogear_domain.books import (
    SEARCH_PAGES,
    Book,
    BookRejection,
    Cover,
    PhotoRejection,
    Recognition,
    RecognitionRejection,
    SearchRejection,
    new_book,
    new_photo,
    new_search,
    new_search_text,
)
from dogear_domain.identifiers import BookId
from dogear_domain.rejection import Rejected

MOST_CANDIDATES = 5


@dataclass(frozen=True, slots=True)
class BookUseCases:
    database: Database
    identifiers: Identifiers
    clock: Clock
    catalogue: Catalogue
    recogniser: Recogniser

    async def search(
        self, text: str, language: str | None = None, author: str | None = None, page: int = 1
    ) -> CandidatePage | Rejected[SearchRejection | CatalogueRejection]:
        searched = new_search(text, language, author, page)
        if isinstance(searched, Rejected):
            return searched
        found = await self.catalogue.search(searched)
        if isinstance(found, Rejected):
            return found
        candidates = [
            candidate
            for candidate in found.candidates
            if searched.language is None or candidate.language == searched.language
        ]
        return CandidatePage(
            candidates=candidates[:MOST_CANDIDATES],
            more=found.more and searched.page < SEARCH_PAGES,
        )

    async def recognise_photo(
        self, content: bytes
    ) -> Recognition | Rejected[PhotoRejection | RecogniserRejection | RecognitionRejection]:
        photo = new_photo(content)
        if isinstance(photo, Rejected):
            return photo
        return await self.recogniser.read_photo(photo)

    async def recognise_text(
        self, text: str
    ) -> Recognition | Rejected[SearchRejection | RecogniserRejection | RecognitionRejection]:
        searched = new_search_text(text)
        if isinstance(searched, Rejected):
            return searched
        return await self.recogniser.read_text(searched)

    async def catalogue_cover(self, cover_id: str) -> Cover | Rejected[CoverRejection]:
        return await self.catalogue.cover(cover_id)

    async def stored_cover(self, book_id: BookId) -> Cover | Rejected[CoverRejection]:
        async with self.database.begin() as work:
            cover = await work.books.cover(book_id)
        if cover is None:
            return Rejected("book_cover_unknown")
        return cover

    async def add(
        self,
        title: str,
        language: str,
        page_count: int | None,
        author: str | None = None,
        cover_id: str | None = None,
    ) -> Book | Rejected[BookRejection]:
        book = new_book(BookId(self.identifiers.new()), title, language, page_count, author)
        if isinstance(book, Rejected):
            return book
        # No unit of work is open while the catalogue answers: it may take 10 seconds.
        cover = await self.fetch_cover(cover_id)
        if cover is not None:
            book = replace(book, has_cover=True)
        async with self.database.begin() as work:
            await work.books.add(book, self.clock.now(), cover)
        return book

    async def fetch_cover(self, cover_id: str | None) -> Cover | None:
        """The cover of the candidate, or none: a missing picture stops nobody adding a book."""
        if cover_id is None:
            return None
        answer = await self.catalogue.cover(cover_id)
        return None if isinstance(answer, Rejected) else answer

    async def list_all(self) -> Sequence[Book]:
        async with self.database.begin() as work:
            return await work.books.list_all()
