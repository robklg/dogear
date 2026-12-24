import pytest

from dogear_domain.reading import (
    CharacterNote,
    EventNote,
    OpenQuestionNote,
    Page,
    PageDigest,
    PageText,
    is_usable,
    place_notes,
)


def page(text: str, number: int | None = None) -> Page:
    return Page(
        number=number,
        words=len(text.split()),
        digest=PageDigest(text),
        text=PageText(text),
        framing="whole",
        legibility="clear",
    )


def event(quote: str) -> EventNote:
    return EventNote(what="Fox takes the cheese", why="", quote=quote)


PASSAGE = [[page("The crow held a piece of cheese. The fox saw it and was hun-\ngry.", 12)]]


@pytest.mark.requirement("FOLLOW-003")
@pytest.mark.parametrize(
    "quote",
    ["The fox saw it", "the FOX saw it!", "the fox,\nsaw it", "was hungry", "cheese. The fox"],
)
def test_a_note_whose_quote_is_in_the_passage_is_used_with_the_page(quote: str) -> None:
    (note,) = place_notes([event(quote)], PASSAGE)

    assert note.quoted
    assert note.page == 12


@pytest.mark.requirement("FOLLOW-003")
@pytest.mark.requirement("FOLLOW-003")
@pytest.mark.parametrize(
    ("pages", "quote"),
    [
        (("He stopped—and then he ran.",), "and then he ran"),
        (("He stopped—and then he ran.",), "he stopped — and then"),
        (("He stopped\N{EN DASH}and then he ran.",), "stopped and then"),
        (("And the old man said -", "Then he left."), "the old man said"),
    ],
    ids=["a dash in the text", "a dash in the quote", "an en dash", "a page that ends in a dash"],
)
def test_a_dash_between_words_changes_nothing(pages: tuple[str, ...], quote: str) -> None:
    (note,) = place_notes([event(quote)], [[page(text) for text in pages]])

    assert note.quoted


@pytest.mark.parametrize("quote", ["The fox ate the cheese", "he fox saw", "", "..."])
def test_a_note_whose_quote_is_not_in_the_passage_is_not_used(quote: str) -> None:
    (note,) = place_notes([event(quote)], PASSAGE)

    assert not note.quoted
    assert note.page is None


@pytest.mark.requirement("FOLLOW-003")
def test_the_page_is_that_where_the_quote_starts_also_over_a_page_break() -> None:
    parts = [[page("The fox walked to the old", 3), page("mill by the river.", 4)]]

    over, after = place_notes([event("to the old mill"), event("mill by the river")], parts)

    assert (over.page, after.page) == (3, 4)


@pytest.mark.requirement("FOLLOW-003")
def test_a_word_that_a_page_break_divides_is_one_word() -> None:
    parts = [[page("The fox was very hun-", 3), page("gry that day.", 4)]]

    (note,) = place_notes([event("very hungry that day")], parts)

    assert note.quoted
    assert note.page == 3


@pytest.mark.requirement("FOLLOW-003")
def test_a_quote_does_not_run_over_absent_pages() -> None:
    parts = [[page("The fox walked to the old", 3)], [page("mill by the river.", 6)]]

    (note,) = place_notes([event("to the old mill")], parts)

    assert not note.quoted


@pytest.mark.requirement("FOLLOW-003")
def test_a_note_of_a_page_without_a_number_has_none() -> None:
    (note,) = place_notes([event("by the river")], [[page("A mill by the river.")]])

    assert note.quoted
    assert note.page is None


@pytest.mark.requirement("FOLLOW-003")
def test_each_kind_of_note_needs_its_quote() -> None:
    contents = [
        CharacterNote(who="The fox", what="wants cheese", quote="The fox saw it"),
        OpenQuestionNote(question="Will the crow sing?", quote="nothing like it"),
    ]

    assert [note.quoted for note in place_notes(contents, PASSAGE)] == [True, False]


@pytest.mark.requirement("FOLLOW-006")
def test_an_answer_of_which_every_note_is_dropped_is_unusable() -> None:
    assert not is_usable(place_notes([event("no such words")], PASSAGE))
    assert is_usable(place_notes([event("no such words"), event("The fox saw")], PASSAGE))
    # A passage can hold nothing to note.
    assert is_usable(place_notes([], PASSAGE))
