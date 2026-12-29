from dataclasses import dataclass, field
from typing import override
from uuid import UUID

import pytest

from dogear_adapters.fakes import MemoryDatabase, ScriptedCatalogue, ScriptedRecogniser
from dogear_application.books import BookDetails, BookUseCases
from dogear_application.ports import (
    Candidate,
    CandidatePage,
    Catalogue,
    CatalogueRejection,
    CoverRejection,
    PasswordHash,
)
from dogear_domain.accounts import Account, AccountName
from dogear_domain.books import (
    Author,
    Book,
    BookTitle,
    Cover,
    Recognition,
    Search,
    SearchText,
)
from dogear_domain.identifiers import AccountId, BookId
from dogear_domain.language import Language
from dogear_domain.photo import Photo
from dogear_domain.rejection import Rejected

FOX = Candidate(
    title="The Fox and the Crow",
    author="Aesop",
    language=Language("en"),
    page_count=48,
    other_page_counts=(52,),
    cover_id="8461797",
)
PICTURE = Cover(b"\xff\xd8\xff\xe0 a picture of a fox")
PARENT = Account(id=AccountId(UUID(int=1)), name=AccountName("A parent"), role="parent")
READER = Account(id=AccountId(UUID(int=101)), name=AccountName("Reader 101"), role="reader")
OTHER = Account(id=AccountId(UUID(int=102)), name=AccountName("Reader 102"), role="reader")


@pytest.fixture
async def household(with_readers: MemoryDatabase) -> None:
    async with with_readers.begin() as work:
        _ = await work.accounts.add(PARENT, PasswordHash("a hash"))


async def listed(books: BookUseCases) -> list[Book]:
    """The books of the parent, who adds those of the tests that list them."""
    return list(await books.list_all(PARENT))


async def covered(books: BookUseCases, catalogue: ScriptedCatalogue) -> Book:
    """A book of a reader with the cover of a candidate, after which nothing was asked."""
    catalogue.covers["8461797"] = PICTURE
    book = await books.add(
        READER.id, "The Fox and the Crow", "en", 48, BookDetails(cover_id="8461797")
    )
    assert isinstance(book, Book)
    catalogue.asked_covers.clear()
    return book


async def copied(books: BookUseCases, adder: Account, details: BookDetails) -> Book:
    book = await books.add(adder.id, "The Fox and the Crow", "en", 48, details)
    assert isinstance(book, Book)
    return book


@pytest.mark.requirement("BOOK-005")
@pytest.mark.usefixtures("household")
async def test_a_book_keeps_the_cover_of_a_book_that_the_account_sees(
    books: BookUseCases, catalogue: ScriptedCatalogue
) -> None:
    other = await covered(books, catalogue)

    book = await copied(books, READER, BookDetails(cover_of=other.id))
    assert await books.delete(READER, other.id) is None

    assert book.has_cover
    assert await books.stored_cover(READER, book.id) == PICTURE
    assert catalogue.asked_covers == []


@pytest.mark.requirement("BOOK-005")
@pytest.mark.parametrize(
    "why", ["without a cover", "not stored", "not seen", "of a reader, for a parent"]
)
@pytest.mark.usefixtures("household")
async def test_a_book_is_added_without_a_cover_that_no_book_gives(
    books: BookUseCases, catalogue: ScriptedCatalogue, why: str
) -> None:
    adder, named = READER, BookId(UUID(int=999))
    if why == "without a cover":
        named = (await copied(books, READER, BookDetails())).id
    if why == "not seen":
        adder, named = OTHER, (await covered(books, catalogue)).id
    if why == "of a reader, for a parent":
        adder, named = PARENT, (await covered(books, catalogue)).id

    book = await copied(books, adder, BookDetails(cover_of=named))

    assert not book.has_cover
    assert await books.stored_cover(adder, book.id) == Rejected("book_cover_unknown")


@pytest.mark.requirement("BOOK-005")
@pytest.mark.usefixtures("household")
async def test_the_cover_of_a_book_counts_in_place_of_that_of_a_candidate(
    books: BookUseCases, catalogue: ScriptedCatalogue
) -> None:
    other = await covered(books, catalogue)
    catalogue.covers["1"] = Cover(b"\xff\xd8\xff\xe0 a picture of a crow")

    book = await copied(books, READER, BookDetails(cover_id="1", cover_of=other.id))

    assert await books.stored_cover(READER, book.id) == PICTURE
    assert catalogue.asked_covers == []


async def test_an_added_book_is_listed(books: BookUseCases) -> None:
    book = await books.add(PARENT.id, "The Fox and the Crow", "en", 48)

    assert isinstance(book, Book)
    assert await listed(books) == [book]


async def test_books_are_listed_in_the_order_in_which_they_were_added(books: BookUseCases) -> None:
    first = await books.add(PARENT.id, "The Fox and the Crow", "en", 48)
    second = await books.add(PARENT.id, "De vos en de raaf", "nl", None)

    assert await listed(books) == [first, second]


async def test_a_refused_book_is_not_stored(books: BookUseCases) -> None:
    book = await books.add(PARENT.id, "  ", "en", 48)

    assert book == Rejected("book_title_blank")
    assert await listed(books) == []


async def test_a_book_keeps_its_author(books: BookUseCases) -> None:
    book = await books.add(
        PARENT.id, "The Fox and the Crow", "en", 48, BookDetails(author=" Aesop ")
    )

    assert isinstance(book, Book)
    assert book.author == "Aesop"
    assert await listed(books) == [book]


async def test_an_author_that_is_too_long_refuses_the_book(books: BookUseCases) -> None:
    book = await books.add(
        PARENT.id, "The Fox and the Crow", "en", 48, BookDetails(author="a" * 201)
    )

    assert book == Rejected("book_author_too_long")
    assert await listed(books) == []


@pytest.mark.requirement("BOOK-003")
async def test_a_search_gives_the_candidates_of_the_catalogue(
    books: BookUseCases, catalogue: ScriptedCatalogue
) -> None:
    catalogue.candidates = [FOX]

    found = await books.search("  The Fox and the Crow ")

    assert found == CandidatePage([FOX], more=False)
    assert catalogue.searched == [Search(SearchText("The Fox and the Crow"), None, None, 1)]


@pytest.mark.requirement("BOOK-003")
@pytest.mark.parametrize(
    ("text", "code"),
    [("  ", "book_search_blank"), ("a" * 201, "book_search_too_long")],
)
async def test_a_search_that_is_refused_does_not_reach_the_catalogue(
    books: BookUseCases, catalogue: ScriptedCatalogue, text: str, code: str
) -> None:
    assert await books.search(text) == Rejected(code)
    assert catalogue.searched == []


@pytest.mark.requirement("BOOK-003")
async def test_a_search_gives_at_most_five_candidates(
    books: BookUseCases, catalogue: ScriptedCatalogue
) -> None:
    catalogue.candidates = [FOX] * 7

    found = await books.search("fox")

    assert not isinstance(found, Rejected)
    assert len(found.candidates) == 5


@pytest.mark.requirement("BOOK-003")
async def test_a_search_says_whether_the_catalogue_holds_a_next_page(
    books: BookUseCases, catalogue: ScriptedCatalogue
) -> None:
    catalogue.candidates = [FOX]
    catalogue.more = True

    assert await books.search("fox") == CandidatePage([FOX], more=True)


@pytest.mark.requirement("BOOK-003")
async def test_the_last_page_has_no_next_page_even_when_the_catalogue_has_more(
    books: BookUseCases, catalogue: ScriptedCatalogue
) -> None:
    catalogue.candidates = [FOX]
    catalogue.more = True

    assert await books.search("fox", page=10) == CandidatePage([FOX], more=False)
    assert catalogue.searched[-1].page == 10


@pytest.mark.requirement("BOOK-008")
async def test_a_named_language_drops_a_candidate_in_another_or_no_language(
    books: BookUseCases, catalogue: ScriptedCatalogue
) -> None:
    dutch = Candidate(title="De vos en de raaf", language=Language("nl"))
    catalogue.candidates = [FOX, Candidate(title="Reynard"), dutch]

    assert await books.search("vos", language="nl") == CandidatePage([dutch], more=False)
    assert catalogue.searched[-1].language == Language("nl")


@pytest.mark.requirement("BOOK-009")
async def test_a_named_author_reaches_the_catalogue(
    books: BookUseCases, catalogue: ScriptedCatalogue
) -> None:
    catalogue.candidates = [FOX]

    _ = await books.search("fox", author=" Aesop ")

    assert catalogue.searched[-1].author == "Aesop"


@pytest.mark.requirement("BOOK-003")
async def test_a_page_out_of_range_does_not_reach_the_catalogue(
    books: BookUseCases, catalogue: ScriptedCatalogue
) -> None:
    assert await books.search("fox", page=0) == Rejected("book_search_page_out_of_range")
    assert catalogue.searched == []


@pytest.mark.requirement("BOOK-009")
async def test_an_author_that_is_too_long_does_not_reach_the_catalogue(
    books: BookUseCases, catalogue: ScriptedCatalogue
) -> None:
    assert await books.search("fox", author="a" * 201) == Rejected("book_search_author_too_long")
    assert catalogue.searched == []


@pytest.mark.requirement("BOOK-008")
async def test_a_language_that_is_no_code_of_iso_639_1_does_not_reach_the_catalogue(
    books: BookUseCases, catalogue: ScriptedCatalogue
) -> None:
    assert await books.search("fox", language="dut") == Rejected("language_malformed")
    assert catalogue.searched == []


@pytest.mark.requirement("BOOK-004")
async def test_an_outage_of_the_catalogue_is_the_answer_to_a_search(
    books: BookUseCases, catalogue: ScriptedCatalogue
) -> None:
    catalogue.candidates = Rejected("book_catalogue_unavailable")

    assert await books.search("fox") == Rejected("book_catalogue_unavailable")


async def test_the_cover_of_a_candidate_comes_from_the_catalogue(
    books: BookUseCases, catalogue: ScriptedCatalogue
) -> None:
    catalogue.covers["8461797"] = PICTURE

    assert await books.catalogue_cover("8461797") == PICTURE
    assert await books.catalogue_cover("1") == Rejected("book_cover_unknown")


@pytest.mark.requirement("BOOK-005")
async def test_a_book_added_with_a_cover_stores_the_cover(
    books: BookUseCases, catalogue: ScriptedCatalogue
) -> None:
    catalogue.covers["8461797"] = PICTURE

    book = await books.add(
        PARENT.id, "The Fox and the Crow", "en", 48, BookDetails(cover_id="8461797")
    )

    assert isinstance(book, Book)
    assert book.has_cover
    assert await listed(books) == [book]
    assert await books.stored_cover(PARENT, book.id) == PICTURE


@pytest.mark.requirement("BOOK-005")
@pytest.mark.parametrize(
    "answer",
    [Rejected("book_catalogue_unavailable"), Rejected("book_cover_unknown")],
)
async def test_a_book_is_added_without_a_cover_that_the_catalogue_does_not_give(
    books: BookUseCases,
    catalogue: ScriptedCatalogue,
    answer: Rejected[CoverRejection],
) -> None:
    catalogue.covers["8461797"] = answer

    book = await books.add(
        PARENT.id, "The Fox and the Crow", "en", 48, BookDetails(cover_id="8461797")
    )

    assert isinstance(book, Book)
    assert not book.has_cover
    assert await books.stored_cover(PARENT, book.id) == Rejected("book_cover_unknown")


@pytest.mark.requirement("BOOK-005")
async def test_a_refused_book_does_not_ask_the_catalogue(
    books: BookUseCases, catalogue: ScriptedCatalogue
) -> None:
    book = await books.add(PARENT.id, "  ", "en", 48, BookDetails(cover_id="8461797"))

    assert book == Rejected("book_title_blank")
    assert catalogue.asked_covers == []


async def test_a_book_without_a_cover_has_none_to_show(books: BookUseCases) -> None:
    book = await books.add(PARENT.id, "The Fox and the Crow", "en", 48)

    assert isinstance(book, Book)
    assert await books.stored_cover(PARENT, book.id) == Rejected("book_cover_unknown")
    assert await books.stored_cover(PARENT, BookId(UUID(int=99))) == Rejected("book_cover_unknown")


@dataclass(slots=True)
class WatchingCatalogue(Catalogue):
    """Says how many units of work were open when it was asked for a cover."""

    database: MemoryDatabase
    open_when_asked: list[int] = field(default_factory=list)

    @override
    async def search(self, search: Search) -> CandidatePage | Rejected[CatalogueRejection]:
        return CandidatePage([], more=False)

    @override
    async def cover(self, cover_id: str) -> Cover | Rejected[CoverRejection]:
        self.open_when_asked.append(self.database.open_units)
        return PICTURE


@pytest.mark.requirement("BOOK-005")
async def test_no_unit_of_work_is_open_while_the_catalogue_is_asked(
    database: MemoryDatabase, books: BookUseCases
) -> None:
    watching = WatchingCatalogue(database)
    asking = BookUseCases(
        database=database,
        identifiers=books.identifiers,
        clock=books.clock,
        catalogue=watching,
        recogniser=books.recogniser,
    )

    _ = await asking.add(
        PARENT.id, "The Fox and the Crow", "en", 48, BookDetails(cover_id="8461797")
    )

    assert watching.open_when_asked == [0]


OWLS = Recognition(
    title=BookTitle("A Tale of Three Owls"),
    author=Author("Ada Quill"),
    isbn=None,
    language=Language("en"),
)
JPEG = b"\xff\xd8\xff\xe0 a photo"


@pytest.mark.requirement("BOOK-010")
async def test_a_photo_reaches_the_recogniser_once_and_its_recognition_is_returned(
    books: BookUseCases, recogniser: ScriptedRecogniser
) -> None:
    recogniser.answer = OWLS

    assert await books.recognise_photo(JPEG) == OWLS
    assert recogniser.photos == [Photo(content=JPEG, media_type="image/jpeg")]


@pytest.mark.requirement("BOOK-010")
@pytest.mark.parametrize(
    ("content", "code"),
    [
        (b"GIF89a", "book_photo_malformed"),
        (b"\xff\xd8\xff" + bytes(2 * 1024 * 1024), "book_photo_too_large"),
    ],
)
async def test_a_refused_photo_asks_the_recogniser_nothing(
    books: BookUseCases, recogniser: ScriptedRecogniser, content: bytes, code: str
) -> None:
    assert await books.recognise_photo(content) == Rejected(code)
    assert recogniser.photos == []


@pytest.mark.requirement("BOOK-011")
async def test_a_text_reaches_the_recogniser_once_and_its_recognition_is_returned(
    books: BookUseCases, recogniser: ScriptedRecogniser
) -> None:
    recogniser.answer = OWLS

    assert await books.recognise_text("  a tale of three owls by quill ") == OWLS
    assert recogniser.texts == [SearchText("a tale of three owls by quill")]


@pytest.mark.requirement("BOOK-011")
@pytest.mark.parametrize(
    ("text", "code"), [("  ", "book_search_blank"), ("a" * 201, "book_search_too_long")]
)
async def test_a_refused_text_asks_the_recogniser_nothing(
    books: BookUseCases, recogniser: ScriptedRecogniser, text: str, code: str
) -> None:
    assert await books.recognise_text(text) == Rejected(code)
    assert recogniser.texts == []


@pytest.mark.requirement("BOOK-012")
async def test_a_recognition_that_names_no_title_and_no_isbn_is_passed_on_as_refused(
    books: BookUseCases, recogniser: ScriptedRecogniser
) -> None:
    recogniser.answer = Rejected("book_not_recognised")

    assert await books.recognise_photo(JPEG) == Rejected("book_not_recognised")
    assert await books.recognise_text("hmm") == Rejected("book_not_recognised")


@pytest.mark.requirement("BOOK-010")
async def test_an_unavailable_recogniser_is_an_outage(
    books: BookUseCases, recogniser: ScriptedRecogniser
) -> None:
    recogniser.answer = Rejected("book_recognition_unavailable")

    assert await books.recognise_photo(JPEG) == Rejected("book_recognition_unavailable")
    assert await books.recognise_text("owls") == Rejected("book_recognition_unavailable")
