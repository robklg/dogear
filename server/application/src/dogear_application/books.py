"""Finding, adding and listing the books of the household."""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import timedelta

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
    UnitOfWork,
)
from dogear_application.quiz import history_of, time_of
from dogear_domain.accounts import Account, sees_every_cover
from dogear_domain.books import (
    SEARCH_PAGES,
    Book,
    BookRejection,
    Cover,
    DeletionRejection,
    PhotoRejection,
    Recognition,
    RecognitionRejection,
    SearchRejection,
    deletion_refusal,
    new_book,
    new_photo,
    new_search,
    new_search_text,
)
from dogear_domain.identifiers import AccountId, BookId
from dogear_domain.rejection import Rejected

MOST_CANDIDATES = 5


async def time_read(work: UnitOfWork, book_id: BookId, account: Account) -> tuple[int, timedelta]:
    """The handed-in reading sessions of the account in the book, and their reading time."""
    history = await history_of(work, account)
    own = [session for session in history.sessions if session.book == book_id]
    await history.gather(work, own)
    total = timedelta(0)
    for session in own:
        time = await time_of(work, history, session, history.facts[session.id], untold=False)
        total += time.counted
    return len(own), total


@dataclass(frozen=True, slots=True)
class BookDetails:
    """What a book can have and many lack."""

    author: str | None = None
    cover_id: str | None = None
    # A book of the adder, whose cover counts in place of that of `cover_id`.
    cover_of: BookId | None = None


NO_DETAILS = BookDetails()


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

    async def stored_cover(
        self, principal: Account, book_id: BookId
    ) -> Cover | Rejected[CoverRejection]:
        async with self.database.begin() as work:
            every = sees_every_cover(principal)
            seen = await work.books.is_seen(book_id, principal.id, every_book=every)
            cover = await work.books.cover(book_id) if seen else None
        if cover is None:
            return Rejected("book_cover_unknown")
        return cover

    async def add(
        self,
        adder: AccountId,
        title: str,
        language: str,
        page_count: int | None,
        details: BookDetails = NO_DETAILS,
    ) -> Book | Rejected[BookRejection]:
        book = new_book(BookId(self.identifiers.new()), title, language, page_count, details.author)
        if isinstance(book, Rejected):
            return book
        # No unit of work is open while the catalogue answers: it may take 10 seconds.
        cover = None
        if details.cover_of is None:
            cover = await self.fetch_cover(details.cover_id)
        async with self.database.begin() as work:
            named = details.cover_of
            if named is not None and await work.books.is_seen(named, adder, every_book=False):
                cover = await work.books.cover(named)
            book = replace(book, has_cover=cover is not None)
            await work.books.add(book, self.clock.now(), adder, cover)
        return book

    async def fetch_cover(self, cover_id: str | None) -> Cover | None:
        """The cover of the candidate, or none: a missing picture stops nobody adding a book."""
        if cover_id is None:
            return None
        answer = await self.catalogue.cover(cover_id)
        return None if isinstance(answer, Rejected) else answer

    async def list_all(self, principal: Account) -> Sequence[Book]:
        """The books of this account."""
        async with self.database.begin() as work:
            return await work.books.list_of(principal.id)

    async def delete(
        self, principal: Account, book_id: BookId
    ) -> Rejected[DeletionRejection] | None:
        """Delete what is stored of the book for this account."""
        async with self.database.begin() as work:
            if not await work.books.is_seen(book_id, principal.id, every_book=False):
                return Rejected("book_unknown")
            await work.books.hold(book_id)
            stored = await work.reading_sessions.hold_of_book(book_id)
            refusal = deletion_refusal(*await time_read(work, book_id, principal))
            if refusal is not None:
                return refusal
            own = [session for session, reader in stored if reader == principal.id]
            for session in own:
                await work.reading_sessions.discard(session)
            await work.pages.remove_finishes(book_id, principal.id)
            await work.books.unlink(book_id, principal.id)
            if await work.books.has_owner(book_id) or len(own) < len(stored):
                return None
            await work.pages.remove_finishes(book_id, None)
            await work.books.remove(book_id)
        return None
