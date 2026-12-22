import pytest

from dogear_adapters.no_catalogue import NoCatalogue
from dogear_domain.books import Search, SearchText
from dogear_domain.rejection import Rejected


@pytest.mark.requirement("PRIV-004")
async def test_a_core_server_without_a_catalogue_says_that_it_is_unavailable() -> None:
    catalogue = NoCatalogue()

    assert await catalogue.search(Search(SearchText("fox"), None, None, 1)) == Rejected(
        "book_catalogue_unavailable"
    )
    assert await catalogue.cover("22") == Rejected("book_catalogue_unavailable")
