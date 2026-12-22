import asyncio
import logging
import logging.config
from collections.abc import AsyncIterator, Callable, Generator, Sequence
from contextlib import contextmanager
from datetime import timedelta
from typing import final, override
from urllib.parse import quote

import httpx
import pytest

from dogear_adapters.open_library import TIME_LIMIT, OpenLibraryCatalogue, new_client
from dogear_application.ports import Candidate, CandidatePage, CatalogueRejection
from dogear_domain.books import COVER_MAX_BYTES, Cover, Search, SearchText
from dogear_domain.language import Language
from dogear_domain.rejection import Rejected
from dogear_logs.setup import CONFIGURATION

JPEG = b"\xff\xd8\xff\xe0 a picture of a fox"
FOX_DOC: dict[str, object] = {
    "key": "/works/OL1W",
    "title": "The Fox and the Crow",
    "author_name": ["Aesop"],
    "cover_i": 11,
    "edition_key": ["OL7M", "OL8M"],
    "editions": {
        "docs": [
            {
                "key": "/books/OL7M",
                "title": "The Fox and the Crow (picture book)",
                "cover_i": 22,
                "language": ["eng"],
            }
        ]
    },
}
ENGLISH = [{"key": "/languages/eng"}]
DETAILS = {
    "OLID:OL7M": {"details": {"title": "x", "number_of_pages": 48, "languages": ENGLISH}},
    "OLID:OL8M": {"details": {"title": "x", "number_of_pages": 52, "languages": ENGLISH}},
}
FOX_WITHOUT_PAGE_COUNTS = Candidate(
    title="The Fox and the Crow (picture book)",
    author="Aesop",
    authors=("Aesop",),
    language=Language("en"),
    cover_id="22",
)
HANDLED = Callable[[httpx.Request], httpx.Response]
LIMIT = timedelta(seconds=5)


def catalogue(
    handler: HANDLED, limit: timedelta = LIMIT
) -> tuple[OpenLibraryCatalogue, list[httpx.Request]]:
    requests: list[httpx.Request] = []

    def record(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return handler(request)

    client = new_client(httpx.MockTransport(record))
    return OpenLibraryCatalogue(client, time_limit=limit), requests


async def candidates(
    found: OpenLibraryCatalogue, text: str
) -> Sequence[Candidate] | Rejected[CatalogueRejection]:
    page = await found.search(Search(SearchText(text), None, None, 1))
    return page if isinstance(page, Rejected) else page.candidates


def search_answer(*docs: object, details: object = DETAILS) -> HANDLED:
    def answer(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/search.json":
            return httpx.Response(200, json={"numFound": len(docs), "docs": list(docs)})
        assert request.url.path == "/api/books"
        return httpx.Response(200, json=details)

    return answer


@pytest.mark.requirement("BOOK-003")
async def test_a_candidate_has_what_the_catalogue_knows_of_the_matching_edition() -> None:
    found, requests = catalogue(search_answer(FOX_DOC))

    assert await candidates(found, "fox crow") == [
        Candidate(
            title="The Fox and the Crow (picture book)",
            author="Aesop",
            authors=("Aesop",),
            language=Language("en"),
            page_count=48,
            other_page_counts=(52,),
            cover_id="22",
        )
    ]
    assert [request.url.path for request in requests] == ["/search.json", "/api/books"]
    assert requests[0].url.params["q"] == "fox crow"
    assert requests[0].url.params["limit"] == "5"
    assert requests[1].url.params["bibkeys"] == "OLID:OL7M,OLID:OL8M"
    assert requests[1].url.params["jscmd"] == "details"


@pytest.mark.requirement("BOOK-003")
async def test_a_work_without_a_matching_edition_gives_the_properties_of_the_work() -> None:
    work: dict[str, object] = {**FOX_DOC, "editions": {"docs": []}, "edition_key": []}
    found, requests = catalogue(search_answer(work))

    assert await candidates(found, "fox") == [
        Candidate(
            title="The Fox and the Crow",
            author="Aesop",
            authors=("Aesop",),
            language=None,
            page_count=None,
            other_page_counts=(),
            cover_id="11",
        )
    ]
    assert [request.url.path for request in requests] == ["/search.json"]


@pytest.mark.requirement("BOOK-003")
async def test_a_work_that_names_only_a_title_is_a_candidate() -> None:
    found, _ = catalogue(search_answer({"key": "/works/OL2W", "title": "De vos en de raaf"}))

    assert await candidates(found, "vos") == [Candidate(title="De vos en de raaf")]


@pytest.mark.requirement("BOOK-003")
async def test_several_authors_are_joined_by_commas() -> None:
    work = {"key": "/works/OL2W", "title": "A Book", "author_name": ["Ann", "Bob"]}
    found, _ = catalogue(search_answer(work))

    assert await candidates(found, "book") == [
        Candidate(title="A Book", author="Ann, Bob", authors=("Ann", "Bob"))
    ]


async def other_page_counts(details: dict[str, object], matching: object) -> Sequence[int]:
    """The other page counts of a work whose first edition matches the search."""
    keys = [key.removeprefix("OLID:") for key in details]
    edition = {"key": "/books/OL7M", "language": matching}
    work = {**FOX_DOC, "edition_key": keys, "editions": {"docs": [edition]}}
    found, _ = catalogue(search_answer(work, details=details))
    answer = await candidates(found, "fox")
    assert not isinstance(answer, Rejected)
    return answer[0].other_page_counts


def edition_of(pages: int | None, *languages: str) -> dict[str, object]:
    named = [{"key": f"/languages/{language}"} for language in languages]
    return {"details": {"number_of_pages": pages, "languages": named}}


@pytest.mark.requirement("BOOK-003")
async def test_the_other_page_counts_are_those_of_editions_in_the_same_language() -> None:
    details: dict[str, object] = {
        "OLID:OL7M": edition_of(48, "eng"),
        "OLID:OL1M": edition_of(52, "eng"),
        "OLID:OL2M": edition_of(60, "dut"),
        "OLID:OL3M": edition_of(61),
        "OLID:OL4M": edition_of(40, "eng"),
    }

    assert await other_page_counts(details, ["eng"]) == (52, 40)


@pytest.mark.requirement("BOOK-003")
async def test_an_edition_of_unknown_language_gives_no_other_page_counts() -> None:
    details: dict[str, object] = {
        "OLID:OL7M": edition_of(48),
        "OLID:OL1M": edition_of(52, "eng"),
        "OLID:OL2M": edition_of(60),
    }

    assert await other_page_counts(details, None) == ()


@pytest.mark.requirement("BOOK-003")
async def test_each_other_page_count_is_given_once_and_only_when_it_is_usable() -> None:
    details: dict[str, object] = {
        "OLID:OL7M": edition_of(48, "eng"),
        "OLID:OL1M": edition_of(48, "eng"),
        "OLID:OL2M": edition_of(52, "eng"),
        "OLID:OL3M": edition_of(52, "eng"),
        "OLID:OL4M": edition_of(0, "eng"),
        "OLID:OL5M": edition_of(None, "eng"),
    }

    assert await other_page_counts(details, ["eng"]) == (52,)


@pytest.mark.requirement("BOOK-003")
async def test_at_most_four_other_page_counts_are_given() -> None:
    details: dict[str, object] = {
        f"OLID:OL{number}M": edition_of(40 + number, "eng") for number in range(7, 14)
    }

    assert await other_page_counts(details, ["eng"]) == (48, 49, 50, 51)


@pytest.mark.requirement("BOOK-003")
async def test_a_work_with_many_editions_is_asked_for_a_few_of_them() -> None:
    keys = [f"OL{number}M" for number in range(100, 400)]
    found, requests = catalogue(search_answer({**FOX_DOC, "edition_key": keys}))

    _ = await candidates(found, "fox")

    asked = requests[1].url.params["bibkeys"].split(",")
    assert asked[0] == "OLID:OL7M"
    assert len(asked) == 13


@pytest.mark.requirement("BOOK-003")
async def test_an_edition_without_a_page_count_gives_none() -> None:
    found, _ = catalogue(search_answer(FOX_DOC, details={"OLID:OL7M": {"details": {}}}))

    answer = await candidates(found, "fox")

    assert not isinstance(answer, Rejected)
    assert answer[0].page_count is None


@pytest.mark.requirement("BOOK-002")
@pytest.mark.parametrize(
    ("languages", "expected"),
    [
        (["dut"], "nl"),
        (["eng"], "en"),
        (["fre"], "fr"),
        (["ger"], "de"),
        (["fry"], "fy"),
        (["spa"], "es"),
        (["tlh"], None),
        (["und"], None),
        (["mul"], None),
        (["zxx"], None),
        (["eng", "dut"], None),
        ([], None),
    ],
)
async def test_the_language_of_an_edition_is_an_iso_639_1_code(
    languages: list[str], expected: str | None
) -> None:
    edition = {"key": "/books/OL7M", "title": "T", "language": languages}
    found, _ = catalogue(
        search_answer({"key": "/works/OL1W", "title": "T", "editions": {"docs": [edition]}})
    )

    answer = await candidates(found, "t")

    assert not isinstance(answer, Rejected)
    assert answer[0].language == expected


@pytest.mark.requirement("BOOK-003")
async def test_no_cover_is_a_candidate_without_a_cover() -> None:
    work = {"key": "/works/OL2W", "title": "A Book", "cover_i": -1}
    found, _ = catalogue(search_answer(work))

    assert await candidates(found, "book") == [Candidate(title="A Book")]


@pytest.mark.requirement("BOOK-003")
@pytest.mark.parametrize(
    ("text", "query"),
    [
        ("9780000000002", "isbn:9780000000002"),
        ("978-0-00-000000-2", "isbn:9780000000002"),
        ("0 00 000000 X", "isbn:000000000X"),
        ("12345", "12345"),
        ("The Fox and the Crow", "the fox and the crow"),
    ],
)
async def test_an_isbn_is_searched_as_an_isbn(text: str, query: str) -> None:
    found, requests = catalogue(search_answer())

    assert await candidates(found, text) == []
    assert requests[0].url.params["q"] == query


@pytest.mark.requirement("BOOK-003")
@pytest.mark.parametrize(
    ("text", "query"),
    [
        ("Au feu !", "au feu"),
        ("NOT A FOX", "not a fox"),
        ("Fox AND Crow OR", "fox and crow or"),
        ("Fox - Aesop", "fox aesop"),
        ("Fox -Crow +Hare", "fox crow hare"),
        ("Fox: a story", "fox a story"),
        ('"Fox" (part 2) [old] {x}^2~*?', "fox part 2 old x 2"),
        ("fox && crow || hare / \\", "fox crow hare"),
        ("Tic-tac-toe", "tic-tac-toe"),
        ("l'île d\u2019été", "l'île d\u2019été"),
        ("Go", "title:go"),
        ("X!", "title:x"),
    ],
)
async def test_a_title_is_searched_as_words_and_never_as_a_command(text: str, query: str) -> None:
    found, requests = catalogue(search_answer())

    assert await candidates(found, text) == []
    assert requests[0].url.params["q"] == query


@pytest.mark.requirement("BOOK-003")
async def test_a_search_without_a_word_finds_nothing_and_asks_nothing() -> None:
    found, requests = catalogue(search_answer())

    assert await candidates(found, "?!") == []
    assert requests == []


@pytest.mark.requirement("BOOK-003")
async def test_at_most_five_candidates_are_given() -> None:
    docs = [{"key": f"/works/OL{number}W", "title": f"Book {number}"} for number in range(8)]
    found, _ = catalogue(search_answer(*docs))

    answer = await candidates(found, "book")

    assert not isinstance(answer, Rejected)
    assert len(answer) == 5


@pytest.mark.requirement("PRIV-004")
async def test_a_request_holds_nothing_that_names_the_project_or_a_person() -> None:
    def answer(request: httpx.Request) -> httpx.Response:
        if request.url.host == "covers.openlibrary.org":
            return httpx.Response(200, content=JPEG)
        return search_answer(FOX_DOC)(request)

    found, requests = catalogue(answer)

    _ = await candidates(found, "fox")
    _ = await found.cover("22")

    for request in requests:
        assert "dogear" not in str(request.headers).lower()
        assert "dogear" not in str(request.url).lower()
        assert request.url.host in {"openlibrary.org", "covers.openlibrary.org"}
        assert request.content == b""


@pytest.mark.requirement("BOOK-004")
@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(503),
        httpx.Response(404),
        httpx.Response(200, text="not json"),
        httpx.Response(200, json={"docs": "none"}),
        httpx.Response(200, json={"docs": [{"title": "no key"}]}),
        httpx.Response(200, json={"docs": [{"key": "/works/1", "title": "T", "cover_i": "x"}]}),
    ],
)
async def test_an_answer_that_cannot_be_read_is_an_outage(response: httpx.Response) -> None:
    found, _ = catalogue(lambda _: response)

    assert await candidates(found, "fox") == Rejected("book_catalogue_unavailable")


@pytest.mark.requirement("BOOK-004")
async def test_a_failure_to_connect_is_an_outage() -> None:
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("no route", request=request)

    found, _ = catalogue(refuse)

    assert await candidates(found, "fox") == Rejected("book_catalogue_unavailable")


@pytest.mark.requirement("BOOK-003")
@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(502),
        httpx.Response(200, text="not json"),
        httpx.Response(200, json={"OLID:OL7M": {"details": {"number_of_pages": "many"}}}),
    ],
)
async def test_books_that_are_found_are_given_when_their_page_counts_are_not(
    response: httpx.Response,
) -> None:
    def answer(request: httpx.Request) -> httpx.Response:
        return search_answer(FOX_DOC)(request) if request.url.path == "/search.json" else response

    found, _ = catalogue(answer)

    assert await candidates(found, "fox") == [FOX_WITHOUT_PAGE_COUNTS]


@pytest.mark.requirement("BOOK-003")
async def test_page_counts_that_take_too_long_are_left_out() -> None:
    class SlowDetails(httpx.AsyncBaseTransport):
        @override
        async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
            if request.url.path != "/search.json":
                await asyncio.sleep(5)
            return search_answer(FOX_DOC)(request)

    found = OpenLibraryCatalogue(new_client(SlowDetails()), time_limit=timedelta(milliseconds=200))

    assert await candidates(found, "fox") == [FOX_WITHOUT_PAGE_COUNTS]


@pytest.mark.requirement("BOOK-004")
async def test_the_whole_search_has_one_time_limit() -> None:
    async def slow() -> None:
        await asyncio.sleep(1)

    requests = 0

    class Slow(httpx.AsyncBaseTransport):
        @override
        async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
            nonlocal requests
            requests += 1
            await slow()
            return httpx.Response(200, json={"docs": []})

    found = OpenLibraryCatalogue(new_client(Slow()), time_limit=timedelta(milliseconds=50))

    assert await candidates(found, "fox") == Rejected("book_catalogue_unavailable")
    assert requests == 1


def test_the_time_limit_of_a_question_is_ten_seconds() -> None:
    assert timedelta(seconds=10) == TIME_LIMIT


@final
class Chunks(httpx.AsyncByteStream):
    """A body of `count` chunks. `sent` says how many were read."""

    def __init__(self, chunk: bytes, count: int) -> None:
        self.chunk = chunk
        self.count = count
        self.sent = 0

    @override
    async def __aiter__(self) -> AsyncIterator[bytes]:
        for _ in range(self.count):
            self.sent += 1
            yield self.chunk


@pytest.mark.requirement("BOOK-005")
async def test_a_cover_is_fetched_by_its_identifier_through_a_redirect() -> None:
    def answer(request: httpx.Request) -> httpx.Response:
        if request.url.host == "covers.openlibrary.org":
            return httpx.Response(302, headers={"location": "https://ia8.us.archive.org/22.jpg"})
        return httpx.Response(200, content=JPEG)

    found, requests = catalogue(answer)

    assert await found.cover("22") == Cover(JPEG)
    assert str(requests[0].url) == "https://covers.openlibrary.org/b/id/22-L.jpg?default=false"
    assert [request.url.host for request in requests] == [
        "covers.openlibrary.org",
        "ia8.us.archive.org",
    ]


@pytest.mark.requirement("BOOK-005")
async def test_an_unknown_cover_is_unknown() -> None:
    found, _ = catalogue(lambda _: httpx.Response(404))

    assert await found.cover("22") == Rejected("book_cover_unknown")


@pytest.mark.requirement("PRIV-004")
@pytest.mark.parametrize("cover_id", ["", "-1", "../x", "22.jpg", "2 2", "١٢"])
async def test_an_identifier_that_the_catalogue_did_not_give_is_not_sent(cover_id: str) -> None:
    found, requests = catalogue(lambda _: httpx.Response(200, content=JPEG))

    assert await found.cover(cover_id) == Rejected("book_cover_unknown")
    assert requests == []


@pytest.mark.requirement("BOOK-005")
@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(200, content=b"<html>not a picture</html>"),
        httpx.Response(200, content=b""),
        httpx.Response(500),
        httpx.Response(403),
    ],
)
async def test_a_cover_that_cannot_be_read_is_an_outage(response: httpx.Response) -> None:
    found, _ = catalogue(lambda _: response)

    assert await found.cover("22") == Rejected("book_catalogue_unavailable")


@pytest.mark.requirement("BOOK-005")
async def test_a_cover_over_one_mebibyte_is_not_read_to_its_end() -> None:
    body = Chunks(JPEG + b"x" * 65_000, count=10_000)
    found, _ = catalogue(lambda _: httpx.Response(200, stream=body))

    assert await found.cover("22") == Rejected("book_catalogue_unavailable")
    assert body.sent * 65_000 < 2 * COVER_MAX_BYTES


@pytest.mark.requirement("PRIV-004")
@pytest.mark.parametrize(
    "location",
    [
        "http://localhost:8001/",
        "https://localhost/22.jpg",
        "http://archive.org/22.jpg",
        "https://archive.org.test/22.jpg",
        "https://notarchive.org/22.jpg",
        "https://archive.org:8443/22.jpg",
    ],
)
async def test_a_redirect_to_another_service_is_not_followed(location: str) -> None:
    found, requests = catalogue(lambda _: httpx.Response(302, headers={"location": location}))

    assert await found.cover("22") == Rejected("book_catalogue_unavailable")
    assert len(requests) == 1


@pytest.mark.requirement("BOOK-005")
async def test_redirects_are_followed_a_few_times_only() -> None:
    def forever(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            302, headers={"location": f"https://archive.org/{len(request.url.path)}x"}
        )

    found, requests = catalogue(forever)

    assert await found.cover("22") == Rejected("book_catalogue_unavailable")
    assert len(requests) == 4


@pytest.mark.requirement("BOOK-004")
async def test_a_cover_has_the_time_limit_too() -> None:
    class Slow(httpx.AsyncBaseTransport):
        @override
        async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
            await asyncio.sleep(1)
            return httpx.Response(200, content=JPEG)

    found = OpenLibraryCatalogue(new_client(Slow()), time_limit=timedelta(milliseconds=50))

    assert await found.cover("22") == Rejected("book_catalogue_unavailable")


TEXT = "zebra quokka & 100% fjord"


@contextmanager
def lines_as_the_server_writes_them() -> Generator[None]:
    root = logging.getLogger()
    level, handlers = root.level, root.handlers[:]
    logging.config.dictConfig(CONFIGURATION)
    try:
        yield
    finally:
        root.setLevel(level)
        root.handlers[:] = handlers


@pytest.mark.requirement("PRIV-004")
@pytest.mark.parametrize("outcome", ["answer", "outage", "unreadable"])
async def test_no_log_line_holds_the_search_text(
    outcome: str, capsys: pytest.CaptureFixture[str]
) -> None:
    def answer(request: httpx.Request) -> httpx.Response:
        if outcome == "outage":
            return httpx.Response(503)
        if outcome == "unreadable":
            return httpx.Response(200, text="not json")
        return search_answer(FOX_DOC)(request)

    found, _ = catalogue(answer)
    with lines_as_the_server_writes_them():
        # The standard library lets httpx write the address of each request.
        logging.getLogger("httpx").setLevel(logging.INFO)
        _ = await candidates(found, TEXT)

    written = capsys.readouterr().out
    # The only lines that name the text are those of a library at level info
    # below the filter: the server writes none of them.
    for line in written.splitlines():
        for form in (TEXT, quote(TEXT), TEXT.replace(" ", "+"), "zebra", "quokka"):
            assert form not in line
    if outcome != "answer":
        assert "book_catalogue_gave_no_answer" in written


def asked(requests: list[httpx.Request]) -> httpx.QueryParams:
    return requests[0].url.params


@pytest.mark.requirement("PRIV-004")
async def test_a_search_by_text_sends_the_text_the_page_and_the_limit_only() -> None:
    found, requests = catalogue(search_answer())

    _ = await found.search(Search(SearchText("fox"), None, None, 1))

    params = asked(requests)
    assert params["q"] == "fox"
    assert params["page"] == "1"
    assert params["limit"] == "5"
    assert set(params) == {"q", "page", "limit", "fields"}


@pytest.mark.requirement("BOOK-008")
async def test_a_language_is_sent_as_a_filter_and_as_the_language_of_the_edition() -> None:
    found, requests = catalogue(search_answer())

    _ = await found.search(Search(SearchText("vos"), Language("nl"), None, 1))

    assert asked(requests)["q"] == "vos language:dut"
    assert asked(requests)["lang"] == "nl"


@pytest.mark.requirement("BOOK-009")
async def test_an_author_is_sent_apart_from_the_text() -> None:
    found, requests = catalogue(search_answer())

    _ = await found.search(Search(SearchText("fox"), None, "Aesop", 1))

    assert asked(requests)["author"] == "Aesop"
    assert asked(requests)["q"] == "fox"


@pytest.mark.requirement("BOOK-003")
async def test_the_page_is_sent() -> None:
    found, requests = catalogue(search_answer())

    _ = await found.search(Search(SearchText("fox"), None, None, 3))

    assert asked(requests)["page"] == "3"


@pytest.mark.requirement("BOOK-003")
@pytest.mark.parametrize(("total", "more"), [(12, True), (10, False), (11, True), (0, False)])
@pytest.mark.parametrize("field", ["numFound", "num_found"])
async def test_a_next_page_exists_when_the_catalogue_holds_more_than_the_pages_so_far(
    field: str, total: int, *, more: bool
) -> None:
    found, _ = catalogue(lambda _: httpx.Response(200, json={field: total, "docs": []}))

    assert await found.search(Search(SearchText("fox"), None, None, 2)) == CandidatePage(
        [], more=more
    )


@pytest.mark.requirement("BOOK-004")
@pytest.mark.parametrize("page", [1, 2, 10])
async def test_an_outage_on_any_page_is_told(page: int) -> None:
    found, _ = catalogue(lambda _: httpx.Response(503))

    assert await found.search(Search(SearchText("fox"), None, None, page)) == Rejected(
        "book_catalogue_unavailable"
    )


def details_with(contributions: list[str] | None) -> dict[str, object]:
    first: dict[str, object] = {"title": "x", "number_of_pages": 48, "languages": ENGLISH}
    if contributions is not None:
        first["contributions"] = contributions
    return {"OLID:OL7M": {"details": first}, "OLID:OL8M": DETAILS["OLID:OL8M"]}


@pytest.mark.requirement("BOOK-003")
@pytest.mark.parametrize(
    ("contributions", "translator"),
    [
        (["Vosmaer, Carel, 1826-1888, tr."], "Carel Vosmaer"),
        (["Doe, Jane, ed.", "Vosmaer, Carel, 1826-1888, tr."], "Carel Vosmaer"),
        (["Carel Vosmaer, tr."], "Carel Vosmaer"),
        (["Doe, Jane, ed."], None),
        ([], None),
        (None, None),
    ],
)
async def test_the_translator_is_the_edition_contribution_that_ends_in_tr(
    contributions: list[str] | None, translator: str | None
) -> None:
    found, _ = catalogue(search_answer(FOX_DOC, details=details_with(contributions)))

    page = await candidates(found, "fox crow")

    assert not isinstance(page, Rejected)
    (candidate,) = page
    assert candidate.translator == translator


def details_naming(fields: dict[str, object]) -> dict[str, object]:
    first: dict[str, object] = {"title": "x", "number_of_pages": 48, "languages": ENGLISH}
    return {"OLID:OL7M": {"details": {**first, **fields}}, "OLID:OL8M": DETAILS["OLID:OL8M"]}


@pytest.mark.requirement("BOOK-015")
@pytest.mark.parametrize(
    ("fields", "publisher", "year"),
    [
        ({"publishers": ["", " Athenaeum "], "publish_date": "March 2012"}, "Athenaeum", 2012),
        ({"publishers": ["Athenaeum"]}, "Athenaeum", None),
        ({"publish_date": "2012-05-01"}, None, 2012),
        ({"publishers": ["x" * 201], "publish_date": "0999"}, None, None),
        ({"publish_date": "9999"}, None, None),
        ({}, None, None),
    ],
)
async def test_a_candidate_names_the_publisher_and_year_of_its_edition(
    fields: dict[str, object], publisher: str | None, year: int | None
) -> None:
    found, _ = catalogue(search_answer(FOX_DOC, details=details_naming(fields)))

    page = await candidates(found, "fox crow")

    assert not isinstance(page, Rejected)
    (candidate,) = page
    assert (candidate.publisher, candidate.year) == (publisher, year)
