import pytest

from dogear_adapters.fakes import ScriptedCatalogue
from dogear_adapters.recent_covers import MOST_COVERS, RecentCovers
from dogear_application.ports import Candidate, CandidatePage
from dogear_domain.books import Cover, Search, SearchText
from dogear_domain.rejection import Rejected

FOX = Cover(b"\xff\xd8\xff fox")


@pytest.mark.requirement("BOOK-005")
async def test_a_cover_that_was_shown_is_there_when_the_catalogue_fails_later() -> None:
    catalogue = ScriptedCatalogue(covers={"22": FOX})
    recent = RecentCovers(catalogue)
    assert await recent.cover("22") == FOX

    catalogue.covers["22"] = Rejected("book_catalogue_unavailable")

    assert await recent.cover("22") == FOX
    assert catalogue.asked_covers == ["22"]


async def test_a_cover_that_the_catalogue_did_not_give_is_asked_again() -> None:
    catalogue = ScriptedCatalogue(covers={"22": Rejected("book_catalogue_unavailable")})
    recent = RecentCovers(catalogue)
    assert await recent.cover("22") == Rejected("book_catalogue_unavailable")

    catalogue.covers["22"] = FOX

    assert await recent.cover("22") == FOX


async def test_the_cover_that_was_used_longest_ago_makes_room_for_a_new_one() -> None:
    numbers = [str(number) for number in range(MOST_COVERS)]
    catalogue = ScriptedCatalogue(covers=dict.fromkeys([*numbers, "new"], FOX))
    recent = RecentCovers(catalogue)
    for number in [*numbers, "0", "new"]:
        assert await recent.cover(number) == FOX
    catalogue.asked_covers.clear()

    for number in ["0", "new", "1"]:
        assert await recent.cover(number) == FOX

    assert catalogue.asked_covers == ["1"]


async def test_a_search_always_goes_to_the_catalogue() -> None:
    fox = Candidate(
        title="The Fox and the Crow",
        author=None,
        language=None,
        page_count=None,
        other_page_counts=(),
        cover_id="22",
    )
    catalogue = ScriptedCatalogue(candidates=[fox])
    recent = RecentCovers(catalogue)

    search = Search(SearchText("fox"), None, None, 1)
    assert await recent.search(search) == CandidatePage([fox], more=False)
    assert await recent.search(search) == CandidatePage([fox], more=False)

    assert catalogue.searched == [search, search]
