from uuid import UUID

import pytest

from dogear_domain.books import (
    Book,
    BookTitle,
    PageCount,
    new_book,
)
from dogear_domain.identifiers import BookId
from dogear_domain.language import Language
from dogear_domain.rejection import Rejected

BOOK = BookId(UUID(int=3))
TITLE = "The Fox and the Crow"
ENGLISH = Language("en")


@pytest.mark.requirement("BOOK-001")
def test_a_book_has_a_title_and_a_page_count() -> None:
    book = new_book(BOOK, TITLE, "en", page_count=48)

    assert book == Book(id=BOOK, title=BookTitle(TITLE), language=ENGLISH, page_count=PageCount(48))


@pytest.mark.requirement("BOOK-001")
def test_a_book_may_lack_a_page_count() -> None:
    book = new_book(BOOK, TITLE, "en", page_count=None)

    assert book == Book(id=BOOK, title=BookTitle(TITLE), language=ENGLISH, page_count=None)


@pytest.mark.requirement("BOOK-001")
def test_a_title_keeps_its_text_without_the_surrounding_whitespace() -> None:
    book = new_book(BOOK, f"  {TITLE} ", "en", page_count=None)

    assert book == Book(id=BOOK, title=BookTitle(TITLE), language=ENGLISH, page_count=None)


@pytest.mark.requirement("BOOK-001")
@pytest.mark.parametrize("title", ["", "   "])
def test_a_blank_title_is_refused(title: str) -> None:
    book = new_book(BOOK, title, "en", page_count=48)

    assert book == Rejected("book_title_blank")


@pytest.mark.requirement("BOOK-001")
def test_a_title_of_the_maximum_length_is_accepted() -> None:
    book = new_book(BOOK, "a" * 200, "en", page_count=48)

    assert isinstance(book, Book)


@pytest.mark.requirement("BOOK-001")
def test_a_title_longer_than_the_maximum_is_refused() -> None:
    book = new_book(BOOK, "a" * 201, "en", page_count=48)

    assert book == Rejected("book_title_too_long")


@pytest.mark.requirement("BOOK-001")
@pytest.mark.parametrize("page_count", [1, 100_000])
def test_a_page_count_at_a_bound_is_accepted(page_count: int) -> None:
    book = new_book(BOOK, TITLE, "en", page_count=page_count)

    assert isinstance(book, Book)


@pytest.mark.requirement("BOOK-001")
@pytest.mark.parametrize("page_count", [-1, 0, 100_001])
def test_a_page_count_outside_the_bounds_is_refused(page_count: int) -> None:
    book = new_book(BOOK, TITLE, "en", page_count=page_count)

    assert book == Rejected("book_page_count_out_of_range")


@pytest.mark.requirement("BOOK-002")
@pytest.mark.parametrize(("code", "language"), [("nl", "nl"), (" FR ", "fr"), ("fry", "fry")])
def test_a_book_records_its_language_as_an_iso_639_code(code: str, language: str) -> None:
    book = new_book(BOOK, TITLE, code, page_count=None)

    assert book == Book(
        id=BOOK, title=BookTitle(TITLE), language=Language(language), page_count=None
    )


@pytest.mark.requirement("BOOK-002")
@pytest.mark.parametrize("code", ["", "e", "dutch", "n1", "en-GB", "ñl"])
def test_a_book_with_a_malformed_language_is_refused(code: str) -> None:
    book = new_book(BOOK, TITLE, code, page_count=None)

    assert book == Rejected("language_malformed")
