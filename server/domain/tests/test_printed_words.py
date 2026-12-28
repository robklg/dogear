import pytest

from dogear_domain.reading import (
    Page,
    PageDigest,
    PageText,
    printed_words,
    words_of,
)


def page(text: str, number: int | None) -> Page:
    return Page(
        number=number,
        words=1,
        digest=PageDigest("a" * 64),
        text=PageText(text),
        framing="whole",
        legibility="clear",
    )


PAGES = [
    page("\u201cDon't go,\u201d said the well-known crow\u2014 . . . the sea\nhor-", 4),
    page("se was hun-\ngry. The fox sat.", None),
]


@pytest.mark.requirement("WORD-012")
def test_the_words_of_pages_are_given_as_they_are_printed() -> None:
    assert printed_words(PAGES) == [
        ("\u201cDon't", 4),
        ("go,\u201d", 4),
        ("said", 4),
        ("the", 4),
        ("well-known", 4),
        ("crow\u2014...", 4),
        ("the", 4),
        ("sea", 4),
        ("horse", 4),
        ("was", None),
        ("hungry.", None),
        ("The", None),
        ("fox", None),
        ("sat.", None),
    ]


@pytest.mark.requirement("WORD-012")
def test_the_compared_words_are_the_printed_ones_by_their_letters() -> None:
    compared = words_of(PAGES)

    assert [word for word, _ in compared] == [
        "dont",
        "go",
        "said",
        "the",
        "wellknown",
        "crow",
        "the",
        "sea",
        "horse",
        "was",
        "hungry",
        "the",
        "fox",
        "sat",
    ]
    assert [number for _, number in compared] == [number for _, number in printed_words(PAGES)]
