from dogear_application.books import BookUseCases
from dogear_domain.books import Book
from dogear_domain.rejection import Rejected


async def test_an_added_book_is_listed(books: BookUseCases) -> None:
    book = await books.add("The Fox and the Crow", "en", 48)

    assert isinstance(book, Book)
    assert await books.list_all() == [book]


async def test_books_are_listed_in_the_order_in_which_they_were_added(books: BookUseCases) -> None:
    first = await books.add("The Fox and the Crow", "en", 48)
    second = await books.add("De vos en de raaf", "nl", None)

    assert await books.list_all() == [first, second]


async def test_a_refused_book_is_not_stored(books: BookUseCases) -> None:
    book = await books.add("  ", "en", 48)

    assert book == Rejected("book_title_blank")
    assert await books.list_all() == []
