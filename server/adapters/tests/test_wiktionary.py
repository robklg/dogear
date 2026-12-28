"""The dictionary on Wiktionary, on a mock transport. Every page here is invented."""

import asyncio
from collections.abc import Callable, Mapping
from datetime import timedelta

import httpx
import pytest

from dogear_adapters.wiktionary import MOST_WORDS, WiktionaryDictionary, new_client
from dogear_application.ports import DictionaryEntry
from dogear_domain.language import Language
from dogear_domain.rejection import Rejected
from dogear_logs.lines import JsonLines, line_of

EN = Language("en")
NL = Language("nl")
LIMIT = timedelta(seconds=5)
UNAVAILABLE = Rejected("dictionary_unavailable")

MORSEL = """==English==
===Etymology===
From somewhere.
===Noun===
{{en-noun}}

# A {{l|en|small}} piece of food.<ref>A book of pages</ref>
#: ''She ate a morsel.''
#* {{quote-book|en|A quotation}}
## A [[little]] bit.<!-- a note
on two lines -->
##: an example
##* a quotation
# A <span class="x">treat</span>.<ref name=a />
==French==
===Noun===
# un morceau
"""
MORSEL_TEXT = "===Noun===\n# A {{l|en|small}} piece of food.\n## A [[little]] bit.\n# A treat."

HONDEN = """== Nederlands ==
{{-noun-form-|nld}}
{{noun-pl|[[hond]]}}
#meervoud van het zelfstandig naamwoord
"""
HOND = """{{=nld=}}
{{-pron-}}
*{{sound}}
{{-noun-|nld}}
# een huisdier dat blaft
{{=eng=}}
# hound
"""


def page(title: str, content: str, revision: int = 7) -> dict[str, object]:
    return {
        "pageid": revision,
        "ns": 0,
        "title": title,
        "revisions": [
            {"revid": revision, "slots": {"main": {"contentmodel": "wikitext", "content": content}}}
        ],
    }


def missing(title: str) -> dict[str, object]:
    return {"ns": 0, "title": title, "missing": True}


def answer(*pages: dict[str, object], **renamed: list[dict[str, str]]) -> httpx.Response:
    return httpx.Response(200, json={"batchcomplete": True, "query": {"pages": pages, **renamed}})


Handler = Callable[[httpx.Request], httpx.Response]


def dictionary(
    *answers: httpx.Response | Handler, contact: str | None = None, limit: timedelta = LIMIT
) -> tuple[WiktionaryDictionary, list[httpx.Request]]:
    requests: list[httpx.Request] = []

    def respond(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        given = answers[min(len(requests), len(answers)) - 1]
        return given(request) if callable(given) else given

    client = new_client(contact, httpx.MockTransport(respond))
    return WiktionaryDictionary(client, time_limit=limit), requests


async def looked_up(
    words: list[str], *answers: httpx.Response | Handler, language: Language = EN
) -> Mapping[str, DictionaryEntry]:
    found, _ = dictionary(*answers)
    result = await found.look_up(language, words)
    assert not isinstance(result, Rejected)
    return result


def titles(request: httpx.Request) -> list[str]:
    return request.url.params["titles"].split("|")


@pytest.mark.requirement("PRIV-010")
@pytest.mark.parametrize(
    ("language", "host"), [(EN, "en.wiktionary.org"), (NL, "nl.wiktionary.org")]
)
async def test_the_request_holds_the_words_and_nothing_else(language: Language, host: str) -> None:
    found, requests = dictionary(answer(missing("morsel")))

    _ = await found.look_up(language, ["morsel", "'s avonds"])

    (request,) = requests
    assert (request.method, request.url.scheme, request.url.host, request.url.path) == (
        "GET",
        "https",
        host,
        "/w/api.php",
    )
    assert dict(request.url.params) == {
        "action": "query",
        "prop": "revisions",
        "rvprop": "ids|content",
        "rvslots": "main",
        "redirects": "1",
        "format": "json",
        "formatversion": "2",
        # A word that starts with no letter has one spelling.
        "titles": "morsel|Morsel|'s avonds",
    }
    assert set(request.headers) == {
        "host",
        "accept",
        "accept-encoding",
        "connection",
        "user-agent",
    }


@pytest.mark.requirement("PRIV-010")
@pytest.mark.parametrize(
    ("contact", "agent"),
    [(None, "dogear/1"), ("https://example.org", "dogear/1 (https://example.org)")],
)
async def test_the_client_names_the_contact_of_the_instance_where_it_has_one(
    contact: str | None, agent: str
) -> None:
    found, requests = dictionary(answer(missing("morsel")), contact=contact)

    _ = await found.look_up(EN, ["morsel"])

    assert requests[0].headers["user-agent"] == agent


@pytest.mark.requirement("PRIV-010")
async def test_a_text_that_may_not_leave_the_instance_is_not_sent() -> None:
    found, requests = dictionary(answer(missing("morsel")))

    result = await found.look_up(EN, ["one two three four five", "r2d2"])

    assert result == {}
    assert requests == []


@pytest.mark.requirement("PRIV-010")
async def test_no_cookie_of_the_dictionary_is_sent_back() -> None:
    first = answer(missing("morsel"))
    first.headers["set-cookie"] = "id=123; Path=/; Domain=.wiktionary.org"
    found, requests = dictionary(first, answer(missing("morsel")))

    _ = await found.look_up(EN, ["morsel"])
    _ = await found.look_up(EN, ["morsel"])

    assert "cookie" not in requests[1].headers
    assert list(found.client.cookies.jar) == []


@pytest.mark.requirement("PRIV-010")
async def test_a_redirect_is_not_followed() -> None:
    moved = httpx.Response(301, headers={"location": "https://elsewhere.example/"})
    found, requests = dictionary(moved)

    assert await found.look_up(EN, ["morsel"]) == UNAVAILABLE

    assert len(requests) == 1


@pytest.mark.requirement("WORD-018")
async def test_an_entry_holds_the_definition_lines_of_its_language() -> None:
    result = await looked_up(["morsel"], answer(page("morsel", MORSEL, 41)))

    assert result == {
        "morsel": DictionaryEntry(MORSEL_TEXT, ("https://en.wiktionary.org/w/index.php?oldid=41",))
    }
    assert "<" not in result["morsel"].text


@pytest.mark.requirement("WORD-018")
async def test_a_label_in_double_angle_brackets_keeps_its_words() -> None:
    content = "==English==\n===Adverb===\n# {{lb|en|chiefly <<old>>, or <<poetic>>}} Gladly."

    result = await looked_up(["morsel"], answer(page("morsel", content)))

    assert result["morsel"].text == "===Adverb===\n# {{lb|en|chiefly old, or poetic}} Gladly."


@pytest.mark.requirement("WORD-018")
@pytest.mark.parametrize("heading", ["{{=nld=}}", "== Nederlands ==", "==Nederlands=="])
async def test_the_dutch_section_is_found_under_each_of_its_headings(heading: str) -> None:
    content = f"{{{{=eng=}}}}\n# a hound\n{heading}\n{{{{-noun-|nld}}}}\n# een dier\n==Fries==\n# x"

    result = await looked_up(["hond"], answer(page("hond", content)), language=NL)

    assert result["hond"].text == "{{-noun-|nld}}\n# een dier"


@pytest.mark.requirement("WORD-018")
@pytest.mark.parametrize(
    "found",
    [
        page("morsel", "==French==\n===Noun===\n# un morceau"),
        page("morsel", "==English==\n===Noun===\n{{en-noun}}"),
        missing("morsel"),
        {"title": "morsel", "invalidreason": "no title", "invalid": True},
    ],
    ids=["another language", "no definition", "missing", "invalid"],
)
async def test_a_page_without_a_definition_of_the_language_is_no_entry(
    found: dict[str, object],
) -> None:
    assert await looked_up(["morsel"], answer(found)) == {}


@pytest.mark.requirement("WORD-018")
async def test_a_title_is_followed_through_normalisation_and_redirects() -> None:
    result = await looked_up(
        ["colour"],
        answer(
            page("color", "==English==\n# A hue."),
            normalized=[{"from": "colour", "to": "Colour"}],
            redirects=[{"from": "Colour", "to": "color"}],
        ),
    )

    assert result["colour"].text == "# A hue."


@pytest.mark.requirement("WORD-018")
async def test_a_word_with_a_combining_accent_is_asked_for_with_a_composed_letter() -> None:
    """The dictionary holds its titles with composed letters (NFC)."""
    found, requests = dictionary(answer(page("caf\u00e9", "==English==\n# A small bar.")))

    result = await found.look_up(EN, ["cafe\u0301"])

    (request,) = requests
    assert titles(request) == ["caf\u00e9", "Caf\u00e9"]
    assert not isinstance(result, Rejected)
    assert result["cafe\u0301"].text == "# A small bar."


@pytest.mark.requirement("WORD-018")
async def test_the_spelling_in_lower_case_goes_before_the_one_with_a_capital() -> None:
    lower = page("mars", "==English==\n# A march.", 1)
    capital = page("Mars", "==English==\n# A planet.", 2)

    both = await looked_up(["mars"], answer(capital, lower))
    only_capital = await looked_up(["mars"], answer(capital, missing("mars")))

    assert (both["mars"].text, only_capital["mars"].text) == ("# A march.", "# A planet.")


@pytest.mark.requirement("WORD-018")
async def test_a_dutch_form_brings_the_lines_of_its_base_form() -> None:
    found, requests = dictionary(answer(page("honden", HONDEN, 3)), answer(page("hond", HOND, 4)))

    result = await found.look_up(NL, ["honden"])

    assert not isinstance(result, Rejected)
    assert result["honden"] == DictionaryEntry(
        "{{-noun-form-|nld}}\n{{noun-pl|[[hond]]}}\n#meervoud van het zelfstandig naamwoord\n"
        "{{-noun-|nld}}\n# een huisdier dat blaft",
        (
            "https://nl.wiktionary.org/w/index.php?oldid=3",
            "https://nl.wiktionary.org/w/index.php?oldid=4",
        ),
    )
    assert titles(requests[1]) == ["hond", "Hond"]


@pytest.mark.requirement("WORD-018")
@pytest.mark.parametrize(
    "template",
    [
        "noun-dim|kat",
        "noun-dim-pl|kat",
        "oudeschrijfwijze|kat",
        "ott-enk|kat",
        "ovt-mv|kat",
        "1ps|kat",
        "2ps|kat",
        "tps|kat",
        "aanv-w|kat",
        "onv-d|kat",
        "volt-d|kat",
        "nld-verb-form|kat",
        "adjc-form|kat",
        "adverb-form|kat",
        "xx-noun-form|kat",
    ],
)
async def test_each_template_for_a_dutch_form_names_the_base_form(template: str) -> None:
    content = f"{{{{=nld=}}}}\n{{{{{template}}}}}"
    found, requests = dictionary(answer(page("katje", content)), answer(missing("kat")))

    result = await found.look_up(NL, ["katje"])

    assert not isinstance(result, Rejected)
    assert result["katje"].text == f"{{{{{template}}}}}"
    assert titles(requests[1]) == ["kat", "Kat"]


@pytest.mark.requirement("WORD-018")
@pytest.mark.parametrize(
    "line",
    [
        "# {{plural of|en|goose}}",
        "# {{infl of|en|goose||ing-form}}",
        "# {{present participle of|en|[[goose]]}}",
        "# {{plural of|en|nocap=1|goose}}",
    ],
)
async def test_an_english_form_names_its_base_form(line: str) -> None:
    found, requests = dictionary(
        answer(page("geese", f"==English==\n{line}")),
        answer(page("goose", "==English==\n# A bird. {{plural of|en|more}}")),
    )

    result = await found.look_up(EN, ["geese"])

    assert not isinstance(result, Rejected)
    assert result["geese"].text == f"{line}\n# A bird. {{{{plural of|en|more}}}}"
    # A base form is not followed further.
    assert len(requests) == 2


@pytest.mark.requirement("WORD-018")
async def test_one_request_asks_for_the_base_forms_of_all_words() -> None:
    found, requests = dictionary(
        answer(
            page("geese", "==English==\n# {{plural of|en|goose}}"),
            page("mice", "==English==\n# {{plural of|en|mouse}}"),
        ),
        answer(missing("goose"), missing("mouse")),
    )

    result = await found.look_up(EN, ["geese", "mice"])

    assert not isinstance(result, Rejected)
    assert [entry.text for entry in result.values()] == [
        "# {{plural of|en|goose}}",
        "# {{plural of|en|mouse}}",
    ]
    assert [titles(each) for each in requests] == [
        ["geese", "Geese", "mice", "Mice"],
        ["goose", "Goose", "mouse", "Mouse"],
    ]


@pytest.mark.requirement("PRIV-010")
async def test_a_base_form_that_may_not_leave_the_instance_is_not_asked_for() -> None:
    content = "==English==\n# {{plural of|en|a very long term of words}}"
    found, requests = dictionary(answer(page("x", content)))

    result = await found.look_up(EN, ["x"])

    assert not isinstance(result, Rejected)
    assert result["x"].text == "# {{plural of|en|a very long term of words}}"
    assert len(requests) == 1


@pytest.mark.requirement("WORD-018")
async def test_an_entry_holds_whole_lines_of_at_most_2000_characters() -> None:
    lines = [f"# {number:02} " + "a" * 95 for number in range(30)]
    content = "==English==\n" + "\n".join(lines)

    result = await looked_up(["x"], answer(page("x", content)))

    assert result["x"].text == "\n".join(lines[:19])
    assert len(result["x"].text) <= 2000 < len("\n".join(lines[:20]))


@pytest.mark.requirement("WORD-019")
@pytest.mark.parametrize(
    ("given", "reason", "level", "status"),
    [
        (httpx.Response(301), "status", "WARNING", 301),
        (httpx.Response(403), "status", "ERROR", 403),
        (httpx.Response(429), "status", "WARNING", 429),
        (httpx.Response(500), "status", "WARNING", 500),
        (httpx.Response(200, text="<html>"), "answer_unreadable", "WARNING", None),
        (httpx.Response(200, json={"query": []}), "answer_unreadable", "WARNING", None),
        (httpx.Response(200, json={"error": {"code": "x"}}), "error", "WARNING", None),
        (
            answer({"title": "morsel", "revisions": [{"revid": 1, "slots": {"main": {}}}]}),
            "page_without_content",
            "WARNING",
            None,
        ),
        (answer({"title": "morsel"}), "page_without_content", "WARNING", None),
        (
            httpx.Response(200, content=b" " * (10 * 1024 * 1024 + 1)),
            "answer_too_large",
            "WARNING",
            None,
        ),
    ],
)
async def test_an_outage_is_a_rejection_and_a_log_line_without_a_word(
    given: httpx.Response,
    reason: str,
    level: str,
    status: int | None,
    caplog: pytest.LogCaptureFixture,
) -> None:
    found, _ = dictionary(given)

    assert await found.look_up(EN, ["morsel"]) == UNAVAILABLE

    logged_as(caplog, reason, level, status)


def logged_as(
    caplog: pytest.LogCaptureFixture, reason: str, level: str, status: int | None
) -> None:
    (record,) = [each for each in caplog.records if each.name == "dogear_adapters.wiktionary"]
    line = JsonLines().format(record)
    assert record.getMessage() == "dictionary_gave_no_answer"
    assert record.levelname == level
    fields = line_of(record)
    assert (fields["reason"], fields.get("status")) == (reason, status)
    assert "morsel" not in line
    assert "wiktionary.org" not in line


@pytest.mark.requirement("WORD-019")
@pytest.mark.parametrize(
    ("error", "reason"),
    [(httpx.ConnectTimeout, "timeout"), (httpx.ConnectError, "unreachable")],
)
async def test_a_dictionary_that_is_not_reached_is_a_rejection(
    error: type[httpx.TransportError], reason: str, caplog: pytest.LogCaptureFixture
) -> None:
    def fail(request: httpx.Request) -> httpx.Response:
        raise error("morsel", request=request)

    found, _ = dictionary(fail)

    assert await found.look_up(EN, ["morsel"]) == UNAVAILABLE

    logged_as(caplog, reason, "WARNING", None)


@pytest.mark.requirement("WORD-019")
async def test_a_failed_second_request_makes_the_whole_lookup_unavailable() -> None:
    found, requests = dictionary(
        answer(
            page("geese", "==English==\n# {{plural of|en|goose}}"),
            page("morsel", "==English==\n# A piece."),
        ),
        httpx.Response(500),
    )

    assert await found.look_up(EN, ["geese", "morsel"]) == UNAVAILABLE

    assert len(requests) == 2


@pytest.mark.requirement("WORD-019")
async def test_the_time_limit_holds_for_both_requests_together(
    caplog: pytest.LogCaptureFixture,
) -> None:
    async def slow(request: httpx.Request) -> httpx.Response:
        await asyncio.sleep(0.06)
        if "goose" in request.url.params["titles"]:
            return answer(missing("goose"))
        return answer(page("geese", "==English==\n# {{plural of|en|goose}}"))

    client = new_client(None, httpx.MockTransport(slow))
    found = WiktionaryDictionary(client, time_limit=timedelta(seconds=0.1))

    assert await found.look_up(EN, ["geese"]) == UNAVAILABLE

    logged_as(caplog, "timeout", "WARNING", None)


@pytest.mark.requirement("WORD-018")
async def test_one_request_takes_25_words_and_no_more() -> None:
    words = [f"word {chr(ord('a') + number)}" for number in range(MOST_WORDS)]
    found, requests = dictionary(answer())

    assert await found.look_up(EN, words) == {}
    assert len(titles(requests[0])) == 2 * MOST_WORDS == 50

    with pytest.raises(ValueError, match="25"):
        _ = await found.look_up(EN, [*words, "one more"])


def test_the_dictionary_names_itself_and_its_languages() -> None:
    found, _ = dictionary(answer())

    assert (found.name, found.languages) == ("wiktionary-1", {EN, NL})
