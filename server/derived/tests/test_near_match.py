"""Which word of a passage a typed word with a typing mistake is taken as."""

import pytest

from dogear_derived import near_match as module
from dogear_derived.near_match import near_match
from dogear_domain.reading import Page, PageDigest, PageText, Words, printed_words


def page(text: str, number: int = 1) -> Page:
    return Page(
        number=number,
        words=1,
        digest=PageDigest("a" * 64),
        text=PageText(text),
        framing="whole",
        legibility="clear",
    )


def part(*texts: str) -> Words:
    return printed_words([page(text, number) for number, text in enumerate(texts, 1)])


def found(typed: str, *texts: str) -> str | None:
    return near_match([part(*texts)], typed)


@pytest.mark.requirement("WORD-012")
@pytest.mark.parametrize(
    "typed",
    ["morsels", "mosel", "morsal", "mrosel"],
    ids=["a letter more", "a letter less", "another letter", "two swapped"],
)
def test_one_mistake_in_a_word_finds_it(typed: str) -> None:
    assert found(typed, "It dropped a morsel of cheese.") == "morsel"


@pytest.mark.requirement("WORD-012")
@pytest.mark.parametrize(
    ("printed", "typed", "taken"),
    [
        # Four letters allow no mistake.
        ("beak", "bean", False),
        # Five and nine allow one.
        ("abcde", "abcdx", True),
        ("abcde", "abcxx", False),
        ("abcdefghi", "abcdefghx", True),
        ("abcdefghi", "abcdefgxx", False),
        # Ten and fourteen allow two.
        ("abcdefghij", "abcdefghxx", True),
        ("abcdefghij", "abcdefgxxx", False),
        ("abcdefghijklmn", "abcdefghijklxx", True),
        ("abcdefghijklmn", "abcdefghijkxxx", False),
        # And fifteen still two.
        ("abcdefghijklmno", "abcdefghijklmxx", True),
        ("abcdefghijklmno", "abcdefghijklxxx", False),
    ],
)
def test_the_mistakes_that_a_word_allows_grow_with_its_letters(
    printed: str, typed: str, *, taken: bool
) -> None:
    assert found(typed, f"The {printed} sat.") == (printed if taken else None)


@pytest.mark.requirement("WORD-012")
def test_the_shorter_of_the_two_texts_counts() -> None:
    # Five letters were typed, and the word of the book has four.
    assert found("beaks", "The beak.") is None
    assert found("beak", "The beaks.") is None
    assert found("abcdefghix", "The abcdefghi.") == "abcdefghi"
    assert found("abcdefghixx", "The abcdefghi.") is None


@pytest.mark.requirement("WORD-012")
def test_each_value_of_nearly_is_stated_once(monkeypatch: pytest.MonkeyPatch) -> None:
    assert (module.LETTERS_A_MISTAKE, module.MOST_MISTAKES) == (5, 2)

    monkeypatch.setattr(module, "LETTERS_A_MISTAKE", 4)
    assert found("bean", "The beak.") == "beak"

    monkeypatch.setattr(module, "MOST_MISTAKES", 0)
    assert found("bean", "The beak.") is None


@pytest.mark.requirement("WORD-012")
@pytest.mark.parametrize(
    ("typed", "text", "printed"),
    [
        ("FLATERY!", "\u201cFlattery,\u201d said the crow.", "Flattery"),
        ("wellknwn", "A (well-known) fox.", "well-known"),
        ("doesnt'", "The crow doesn\u2019t.", "doesn\u2019t"),
    ],
)
def test_the_word_is_given_as_the_book_prints_it(typed: str, text: str, printed: str) -> None:
    assert found(typed, text) == printed


@pytest.mark.requirement("WORD-012")
@pytest.mark.parametrize(
    ("typed", "text", "printed"),
    [
        ("well known", "A well-known fox.", "well-known"),
        ("sleekotter", "The sleek  otter swam.", "sleek otter"),
        ("sea-horse", "A sea horse.", "sea horse"),
        ("morsel of chese", "A morsel of cheese.", "morsel of cheese"),
        ("sleek oter", "The sleek otter swam.", "sleek otter"),
        ("sleekoter", "The sleek\notter swam.", "sleek otter"),
    ],
)
def test_a_space_or_a_hyphen_is_no_mistake(typed: str, text: str, printed: str) -> None:
    assert found(typed, text) == printed


@pytest.mark.requirement("WORD-012")
@pytest.mark.parametrize(
    ("typed", "text", "printed"),
    [
        ("merry go round", "They sat on the merry-go-round.", "merry-go-round"),
        ("mother in law", "Then his mother-in-law came.", "mother-in-law"),
        ("kop en schotel", "Een kop-en-schotel viel.", "kop-en-schotel"),
        ("mery go round", "They sat on the merry-go-round.", "merry-go-round"),
        # The short word before the term is no part of it.
        ("merry go round", "They sat on a merry-go-round.", "merry-go-round"),
        ("mother in law", "Then a mother-in-law came.", "mother-in-law"),
        # The other way round, and a term of which only a part has a hyphen.
        ("merry-go-round", "They sat on a merry go round.", "merry go round"),
        ("merry-go round", "They sat on a merry go-round.", "merry go-round"),
        ("x-rays", "They took x rays.", "x rays"),
        ("merrygoround", "They sat on a merry-go-round.", "merry-go-round"),
        ("merrygoround horse", "A merry-go-round horse.", "merry-go-round horse"),
    ],
)
def test_a_term_with_hyphens_is_found_however_it_is_divided(
    typed: str, text: str, printed: str
) -> None:
    assert found(typed, text) == printed


@pytest.mark.requirement("WORD-012", "WORD-016")
@pytest.mark.parametrize(
    ("typed", "text", "printed"),
    [
        # However many spaces and hyphens divide a term, there and in what was typed.
        ("well known", "A well-known fox.", "well-known"),
        ("seahorse", "A sea horse.", "sea horse"),
        ("merry go round", "They sat on a merry-go-round.", "merry-go-round"),
        ("merry-go-round", "They sat on a merry go round.", "merry go round"),
        ("merrygoround", "They sat on a merry-go-round.", "merry-go-round"),
        ("merrygoround", "They sat on a merry go round.", "merry go round"),
        ("merrygoround horse", "A merry go round horse.", "merry go round horse"),
        ("lange afstands loper", "Zo snel is de langeafstandsloper.", "langeafstandsloper"),
        ("brand weer auto", "Daar is de brandweerauto.", "brandweerauto"),
        ("brand weer auto", "Daar kwam een brandweerauto.", "brandweerauto"),
        ("de brand weer auto", "Daar is de brandweerauto.", "de brandweerauto"),
        ("never the less", "He is nevertheless glad.", "nevertheless"),
        ("never the less", "I nevertheless went.", "nevertheless"),
        ("never the less", "The crow nevertheless sang.", "nevertheless"),
        # A neighbour that takes no mistake away is no part of the term.
        ("nevr the less", "He is nevertheless glad.", "nevertheless"),
        ("never thelesss", "It was nevertheless a crow.", "nevertheless"),
        ("never the lesss", "It was nevertheless a crow.", "nevertheless"),
        ("vitamin d", "It holds vitamin c.", "vitamin"),
        ("vitamni c", "It holds vitamin c.", "vitamin c"),
        # A word typed without a space or a hyphen starts and ends with no short word.
        ("along", "It is a long way.", None),
        ("together", "He came to get her.", None),
        ("goahead", "They go ahead.", None),
        ("motherinlaw", "Then a mother in law came.", "mother in law"),
        # One typed with a hyphen or a space can.
        ("a-head", "He has a head.", "a head"),
        ("x-rays", "They took x rays.", "x rays"),
        ("go-ahead", "They go ahead.", "go ahead"),
        # A mark that ends a clause ends a term, however print sets it.
        ("seahorse", "He saw the sea, horse and cart.", None),
        ("seahorse", "He saw the sea ... horse and cart.", None),
        ("seahorse", "He saw the sea...horse and cart.", None),
        ("seahorse", "He saw the sea \u2026horse and cart.", None),
        ("seahorse", "He saw the sea\u2014horse and cart.", None),
        ("seahorse", "He saw the sea--horse and cart.", None),
        ("seahorse", "He saw the sea - horse and cart.", None),
        # A quotation mark, and the hyphen of a part of a word, end none.
        ("sleek oter", 'The sleek " otter swam.', "sleek otter"),
        ("zon en feestdaggen", "Open op zon- en feestdagen.", "zon- en feestdagen"),
        # A printed word is taken whole.
        ("roundd", "They sat on a merry-go-round.", None),
    ],
)
def test_what_counts_together_as_a_term(typed: str, text: str, printed: str | None) -> None:
    assert found(typed, text) == printed


@pytest.mark.requirement("WORD-012")
def test_of_equal_mistakes_the_parts_between_hyphens_count_as_words() -> None:
    assert found("sea horse", "The sea-horses and a seashorse.") == "sea-horses"


@pytest.mark.requirement("WORD-012")
def test_a_term_over_the_end_of_a_line_or_a_page_is_found() -> None:
    assert found("sleek oter", "The sleek", "otter swam.") == "sleek otter"
    assert found("flatery", "Such flat-", "tery.") == "flattery"
    assert found("flatery", "Such flat-\ntery.") == "flattery"


@pytest.mark.requirement("WORD-012")
def test_no_run_of_words_goes_from_one_part_into_another() -> None:
    assert near_match([part("The sleek"), part("otter swam.")], "sleekotter") is None


@pytest.mark.requirement("WORD-012")
@pytest.mark.parametrize(("typed", "text"), [("morsel", ""), ("", "A morsel."), ("!", "A.")])
def test_an_empty_passage_or_text_gives_none(typed: str, text: str) -> None:
    assert found(typed, text) is None
    assert near_match([], typed) is None


@pytest.mark.requirement("WORD-012")
def test_the_word_with_fewer_mistakes_wins() -> None:
    assert found("abcdefghij", "abcdefghxx abcdefghix") == "abcdefghix"


@pytest.mark.requirement("WORD-012")
def test_of_equal_mistakes_the_nearer_number_of_words_wins() -> None:
    # "seashorse" and "sea horses" are both one letter off.
    assert found("seahorse", "The sea horses and a seashorse.") == "seashorse"
    # Here the two words have no mistake, and so win.
    assert found("seahorse", "The sea horse and a seashorse.") == "sea horse"


@pytest.mark.requirement("WORD-012")
def test_two_different_words_that_are_as_near_give_none() -> None:
    assert found("morsal", "A morsel and a mortal.") is None


@pytest.mark.requirement("WORD-012")
def test_the_same_word_twice_is_no_tie() -> None:
    assert found("morsal", "A Morsel and a morsel.") == "Morsel"


@pytest.mark.requirement("WORD-012")
def test_a_printed_run_that_is_longer_than_a_word_can_be_gives_none() -> None:
    long = "a" * 61

    assert found("a" * 60, f"The {long}.") is None


@pytest.mark.requirement("WORD-016")
@pytest.mark.parametrize(
    ("typed", "text"),
    [
        ("away", "It is a way out."),
        ("along", "It is a long way."),
        ("abroad", "It is a road."),
        ("inside", "They stood in side streets."),
        ("morselof", "A morsel of cheese."),
    ],
)
def test_one_word_is_not_taken_as_two_of_which_one_is_short(typed: str, text: str) -> None:
    assert found(typed, text) is None


@pytest.mark.requirement("WORD-016")
def test_the_letters_of_a_short_word_are_stated_once(monkeypatch: pytest.MonkeyPatch) -> None:
    assert module.LETTERS_OF_A_PART == 3
    assert found("seahorse", "A sea horse.") == "sea horse"

    monkeypatch.setattr(module, "LETTERS_OF_A_PART", 4)
    assert found("seahorse", "A sea horse.") is None


@pytest.mark.requirement("WORD-016")
@pytest.mark.parametrize(
    "text",
    [
        "He saw the sea. Horse and cart ran.",
        "\u201cThe sea!\u201d Horse and cart ran.",
        "The sea\u2026 horse and cart ran.",
        "He saw the sea, horse and cart.",
        # A mark that stands apart, or before the next word.
        "He saw the sea ... horse and cart.",
        "He saw the sea . . . horse and cart.",
        "He saw the sea \u2026 horse and cart.",
        "He saw the sea \u2026horse and cart.",
        "He saw the sea ...horse and cart.",
        # A dash, as print sets it with and without spaces.
        "He saw the sea \u2013 horse and cart.",
        "He saw the sea\u2014horse and cart.",
        "He saw the sea - horse and cart.",
    ],
)
@pytest.mark.parametrize("typed", ["seahorse", "sea horze"])
def test_no_run_of_words_goes_over_a_mark_that_ends_a_clause(typed: str, text: str) -> None:
    assert found(typed, text) is None


@pytest.mark.requirement("WORD-016")
def test_a_mark_at_the_start_of_a_page_ends_the_clause_of_the_page_before() -> None:
    assert found("seahorse", "He saw the sea", "... horse and cart.") is None


@pytest.mark.requirement("WORD-016")
def test_a_mark_that_ends_no_clause_parts_no_words() -> None:
    assert found("sleek oter", 'The sleek " otter swam.') == "sleek otter"


@pytest.mark.requirement("WORD-012")
@pytest.mark.parametrize(
    ("typed", "text", "printed"),
    [
        ("zon- en feestdaggen", "Open op zon- en feestdagen.", "zon- en feestdagen"),
        ("zon en feestdaggen", "Open op zon- en feestdagen.", "zon- en feestdagen"),
        ("two- and three-leged", "The two- and three-legged stools.", "two- and three-legged"),
        ("inkoop en -verkop", "De inkoop en -verkoop.", "inkoop en -verkoop"),
    ],
)
def test_a_hyphen_that_stands_for_a_part_of_a_word_ends_no_clause(
    typed: str, text: str, printed: str
) -> None:
    assert found(typed, text) == printed


@pytest.mark.requirement("WORD-016")
@pytest.mark.parametrize("mark", ["\u2026", "...", "?...", "...\u201d", "--"])
@pytest.mark.parametrize("typed", ["seahorse", "seahorze", "sea horze"])
def test_no_run_of_words_goes_over_a_mark_without_spaces(typed: str, mark: str) -> None:
    assert found(typed, f"He saw the sea{mark}horse and cart.") is None


@pytest.mark.requirement("WORD-016")
@pytest.mark.parametrize("mark", ["\u2026", "...", "--"])
def test_each_word_beside_a_mark_without_spaces_is_compared_by_itself(mark: str) -> None:
    text = f"He saw a beetle{mark}suddenly it was gone. Two beetles came back."

    assert found("beetle", text) == "beetle"
    assert found("sudenly", text) == "suddenly"


@pytest.mark.requirement("WORD-016")
def test_a_term_after_or_before_such_a_mark_is_found() -> None:
    assert found("sea horze", "He swam \u2013 sea horse \u2026 and all.") == "sea horse"
    assert found("sea horze", "He swam. Sea horse, crab and all.") == "Sea horse"
