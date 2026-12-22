from uuid import UUID

import pytest

from dogear_domain.books import (
    AUTHOR_MAX_LENGTH,
    COVER_MAX_BYTES,
    SEARCH_MAX_LENGTH,
    Author,
    Book,
    BookTitle,
    Cover,
    PageCount,
    SearchText,
    new_book,
    new_cover,
    new_search_text,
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
@pytest.mark.parametrize(("code", "language"), [("nl", "nl"), (" FR ", "fr"), ("fy", "fy")])
def test_a_book_records_its_language_as_an_iso_639_1_code(code: str, language: str) -> None:
    book = new_book(BOOK, TITLE, code, page_count=None)

    assert book == Book(
        id=BOOK, title=BookTitle(TITLE), language=Language(language), page_count=None
    )


@pytest.mark.requirement("BOOK-002")
@pytest.mark.parametrize("code", ["", "e", "dutch", "n1", "en-GB", "ñl", "dut", "xx"])
def test_a_book_with_a_malformed_language_is_refused(code: str) -> None:
    book = new_book(BOOK, TITLE, code, page_count=None)

    assert book == Rejected("language_malformed")


@pytest.mark.requirement("BOOK-001")
def test_a_book_may_have_an_author() -> None:
    book = new_book(BOOK, TITLE, "en", page_count=None, author="  Aesop ")

    assert book == Book(
        id=BOOK,
        title=BookTitle(TITLE),
        language=ENGLISH,
        page_count=None,
        author=Author("Aesop"),
    )


@pytest.mark.requirement("BOOK-001")
@pytest.mark.parametrize("author", [None, "", "   "])
def test_a_blank_author_means_no_author(author: str | None) -> None:
    book = new_book(BOOK, TITLE, "en", page_count=None, author=author)

    assert isinstance(book, Book)
    assert book.author is None


@pytest.mark.requirement("BOOK-001")
def test_an_author_of_the_maximum_length_is_accepted() -> None:
    book = new_book(BOOK, TITLE, "en", page_count=None, author="a" * AUTHOR_MAX_LENGTH)

    assert isinstance(book, Book)


@pytest.mark.requirement("BOOK-001")
def test_an_author_longer_than_the_maximum_is_refused() -> None:
    book = new_book(BOOK, TITLE, "en", page_count=None, author="a" * (AUTHOR_MAX_LENGTH + 1))

    assert book == Rejected("book_author_too_long")


@pytest.mark.requirement("BOOK-001")
def test_the_bounds_of_the_author_and_the_search_are_200_characters() -> None:
    assert (AUTHOR_MAX_LENGTH, SEARCH_MAX_LENGTH) == (200, 200)


def test_a_new_book_has_no_cover_yet() -> None:
    book = new_book(BOOK, TITLE, "en", page_count=None)

    assert isinstance(book, Book)
    assert book.has_cover is False


@pytest.mark.requirement("BOOK-003")
def test_a_search_text_keeps_its_text_without_the_surrounding_whitespace() -> None:
    assert new_search_text(f"  {TITLE}\n") == SearchText(TITLE)


@pytest.mark.requirement("BOOK-003")
@pytest.mark.parametrize("text", ["", "  \t\n"])
def test_a_blank_search_is_refused(text: str) -> None:
    assert new_search_text(text) == Rejected("book_search_blank")


@pytest.mark.requirement("BOOK-003")
def test_a_search_at_the_maximum_length_is_accepted_and_a_longer_one_is_refused() -> None:
    assert new_search_text("a" * SEARCH_MAX_LENGTH) == SearchText("a" * SEARCH_MAX_LENGTH)
    assert new_search_text("a" * (SEARCH_MAX_LENGTH + 1)) == Rejected("book_search_too_long")


@pytest.mark.requirement("BOOK-005")
def test_a_jpeg_of_at_most_one_mebibyte_is_a_cover() -> None:
    data = b"\xff\xd8\xff" + b"x" * (COVER_MAX_BYTES - 3)

    assert new_cover(data) == Cover(data)


@pytest.mark.requirement("BOOK-005")
@pytest.mark.parametrize(
    "data",
    [b"", b"\xff\xd8", b"GIF89a....", b"\xff\xd8\xff" + b"x" * COVER_MAX_BYTES],
    ids=["empty", "short", "not a jpeg", "too large"],
)
def test_anything_else_is_no_cover(data: bytes) -> None:
    assert new_cover(data) == Rejected("cover_unusable")
