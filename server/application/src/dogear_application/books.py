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
from dogear_domain.accounts import Account, AccountName, sees_every_book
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
from dogear_domain.identifiers import AccountId, BookId, ReadingSessionId
from dogear_domain.rejection import Rejected

MOST_CANDIDATES = 5


async def time_read(
    work: UnitOfWork, book_id: BookId, readers: set[AccountId]
) -> tuple[int, timedelta]:
    """The handed-in reading sessions of these readers in the book, and their reading time."""
    count, total = 0, timedelta(0)
    for reader in readers:
        account = await work.accounts.account(reader)
        if account is None:
            raise LookupError(f"account {reader} is not stored")
        history = await history_of(work, account)
        own = [session for session in history.sessions if session.book == book_id]
        await history.gather(work, own)
        for session in own:
            time = await time_of(work, history, session, history.facts[session.id], untold=False)
            count, total = count + 1, total + time.counted
    return count, total


@dataclass(frozen=True, slots=True)
class BookDetails:
    """What a book can have and many lack."""

    author: str | None = None
    cover_id: str | None = None
    # A book that the adder sees, whose cover counts in place of that of `cover_id`.
    cover_of: BookId | None = None


NO_DETAILS = BookDetails()


@dataclass(frozen=True, slots=True)
class ListedBook:
    """A book as an account sees it in its list."""

    book: Book
    # The names of the accounts of a book that is not one of the account's own, for a parent only.
    belongs_to: tuple[AccountName, ...] | None = None


async def seen_cover(work: UnitOfWork, account: Account, book_id: BookId) -> Cover | None:
    """The cover of the book, where the account sees it and it has one."""
    every = sees_every_book(account)
    if not await work.books.is_seen(book_id, account.id, every_book=every):
        return None
    return await work.books.cover(book_id)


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
            cover = await seen_cover(work, principal, book_id)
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
            if details.cover_of is not None:
                account = await work.accounts.account(adder)
                if account is None:
                    raise LookupError(f"account {adder} is not stored")
                cover = await seen_cover(work, account, details.cover_of)
            book = replace(book, has_cover=cover is not None)
            await work.books.add(book, self.clock.now(), adder, cover)
        return book

    async def fetch_cover(self, cover_id: str | None) -> Cover | None:
        """The cover of the candidate, or none: a missing picture stops nobody adding a book."""
        if cover_id is None:
            return None
        answer = await self.catalogue.cover(cover_id)
        return None if isinstance(answer, Rejected) else answer

    async def list_all(self, principal: Account) -> Sequence[ListedBook]:
        """The books that this account sees."""
        async with self.database.begin() as work:
            if not sees_every_book(principal):
                return [ListedBook(book) for book in await work.books.list_of(principal.id)]
            household = await work.accounts.household()
            owners = await work.books.owners()
            listed: list[ListedBook] = []
            for book in await work.books.list_all():
                of = owners.get(book.id, frozenset[AccountId]())
                names = tuple(each.name for each in household if each.id in of)
                listed.append(ListedBook(book, None if principal.id in of else names))
            return listed

    async def delete(
        self, principal: Account, book_id: BookId
    ) -> Rejected[DeletionRejection] | None:
        """Delete what is stored of the book for this account, and for a parent for every one."""
        async with self.database.begin() as work:
            everyone = sees_every_book(principal)
            if not await work.books.is_seen(book_id, principal.id, every_book=everyone):
                return Rejected("book_unknown")
            await work.books.hold(book_id)
            stored = await work.reading_sessions.hold_of_book(book_id)
            doomed: list[ReadingSessionId] = []
            readers: set[AccountId] = set()
            for session, reader in stored:
                if everyone or reader == principal.id:
                    doomed.append(session)
                    readers.add(reader)
            refusal = deletion_refusal(*await time_read(work, book_id, readers))
            if refusal is not None:
                return refusal
            for session in doomed:
                await work.reading_sessions.discard(session)
            await work.pages.remove_finishes(book_id, None if everyone else principal.id)
            if not everyone:
                await work.books.unlink(book_id, principal.id)
                if await work.books.has_owner(book_id) or len(doomed) < len(stored):
                    return None
                await work.pages.remove_finishes(book_id, None)
            await work.books.remove(book_id)
        return None
