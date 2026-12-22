import string
from itertools import product

import pytest

from dogear_domain.language import (
    BOOK_LANGUAGES_MAX,
    Language,
    bibliographic_code_of,
    iso_639_1_of,
    parse_book_languages,
    parse_language,
)
from dogear_domain.rejection import Rejected

# Ten distinct languages of ISO 639-1.
TEN = ["nl", "en", "fr", "de", "es", "it", "pt", "sv", "da", "fy"]


@pytest.mark.requirement("BOOK-002")
@pytest.mark.parametrize(
    ("text", "code"), [("nl", "nl"), ("NL", "nl"), (" Fr ", "fr"), ("fy", "fy")]
)
def test_a_code_of_iso_639_1_is_a_language(text: str, code: str) -> None:
    assert parse_language(text) == Language(code)


@pytest.mark.requirement("BOOK-002")
@pytest.mark.parametrize("text", ["", "e", "dut", "xx", "en-GB", "dutch", "n1", "ñl", "fry", "sh"])
def test_anything_else_is_no_language(text: str) -> None:
    assert parse_language(text) == Rejected("language_malformed")


@pytest.mark.requirement("BOOK-002")
@pytest.mark.parametrize(
    ("code", "language"),
    [
        ("dut", "nl"),
        ("nld", "nl"),
        ("fre", "fr"),
        ("fra", "fr"),
        ("ger", "de"),
        ("fry", "fy"),
        ("DUT", "nl"),
        ("spa", "es"),
        ("eng", "en"),
    ],
)
def test_a_code_of_iso_639_2_names_its_language_of_iso_639_1(code: str, language: str) -> None:
    assert iso_639_1_of(code) == Language(language)


@pytest.mark.requirement("BOOK-002")
@pytest.mark.parametrize("code", ["tlh", "mul", "und", "zxx", "zzz", "nl", "", "hbs", "scr", "scc"])
def test_a_code_without_a_language_of_iso_639_1_names_none(code: str) -> None:
    assert iso_639_1_of(code) is None


@pytest.mark.requirement("ACC-005")
def test_book_languages_keep_their_order() -> None:
    assert parse_book_languages(["nl", "EN", "fr"]) == (
        Language("nl"),
        Language("en"),
        Language("fr"),
    )


@pytest.mark.requirement("ACC-005")
def test_the_most_book_languages_are_accepted() -> None:
    codes = TEN[:BOOK_LANGUAGES_MAX]

    assert parse_book_languages(codes) == tuple(Language(code) for code in codes)


@pytest.mark.requirement("ACC-005")
@pytest.mark.parametrize(
    ("codes", "rejection"),
    [
        ([], "book_languages_empty"),
        ([*TEN, "ru"], "book_languages_too_many"),
        (["nl", "NL"], "book_languages_repeated"),
        (["nl", "dut"], "language_malformed"),
        (["nl", "xx"], "language_malformed"),
    ],
)
def test_book_languages_outside_the_bounds_are_refused(codes: list[str], rejection: str) -> None:
    assert parse_book_languages(codes) == Rejected(rejection)


@pytest.mark.requirement("BOOK-008")
@pytest.mark.parametrize(
    ("code", "bibliographic"),
    [("nl", "dut"), ("fr", "fre"), ("de", "ger"), ("en", "eng"), ("fy", "fry")],
)
def test_a_language_has_a_bibliographic_code_of_iso_639_2(code: str, bibliographic: str) -> None:
    assert bibliographic_code_of(Language(code)) == bibliographic


@pytest.mark.requirement("BOOK-008")
@pytest.mark.parametrize(
    "code", ["".join(pair) for pair in product(string.ascii_lowercase, repeat=2)]
)
def test_the_bibliographic_code_leads_back_to_its_language(code: str) -> None:
    language = parse_language(code)
    if isinstance(language, Rejected):
        return
    assert iso_639_1_of(bibliographic_code_of(language)) == language
