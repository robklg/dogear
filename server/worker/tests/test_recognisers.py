import pytest

from dogear_worker.ports import ProviderUnavailable, Read, Recogniser
from dogear_worker.providers.fixed_recogniser import FIXED_READ, FixedRecogniser
from dogear_worker.providers.no_recogniser import NoRecogniser


def test_the_fixed_recogniser_reads_the_invented_book_from_a_photo_and_from_a_text() -> None:
    recogniser = FixedRecogniser()

    assert (
        Read(
            title="A Tale of Three Owls",
            author="Ada Quill",
            translator=None,
            isbn=None,
            language="en",
            model_id="fixed",
        )
        == FIXED_READ
    )
    assert isinstance(recogniser, Recogniser)


async def test_the_fixed_recogniser_gives_its_answer_for_any_input() -> None:
    recogniser = FixedRecogniser()

    assert await recogniser.read_photo(b"\xff\xd8", "image/jpeg") == FIXED_READ
    assert await recogniser.read_text("owls by quill") == FIXED_READ


@pytest.mark.requirement("ASM-012")
async def test_the_none_recogniser_is_always_unavailable() -> None:
    recogniser = NoRecogniser()

    assert isinstance(recogniser, Recogniser)
    assert await recogniser.read_photo(b"\xff\xd8", "image/jpeg") == ProviderUnavailable()
    assert await recogniser.read_text("owls") == ProviderUnavailable()
