from dataclasses import dataclass, field
from typing import override

import pytest

from dogear_logs.lines import JsonLines
from dogear_worker.ports import ProviderUnavailable, Read, Recogniser
from dogear_worker.recognition import recognise_photo, recognise_text
from dogear_worker_contract.book_recognition import RecognitionResponse

READ = Read(
    title="Owls",
    author="Quill",
    translator="Eve Reed",
    isbn="0306406152",
    language="en",
    model_id="model-a",
)


@dataclass(slots=True)
class RecordingRecogniser(Recogniser):
    answer: Read | ProviderUnavailable
    received: list[tuple[str, bytes | str]] = field(default_factory=list)

    @override
    async def read_photo(self, content: bytes, media_type: str) -> Read | ProviderUnavailable:
        self.received.append((media_type, content))
        return self.answer

    @override
    async def read_text(self, text: str) -> Read | ProviderUnavailable:
        self.received.append(("text", text))
        return self.answer


async def test_a_read_photo_becomes_a_recognition() -> None:
    recogniser = RecordingRecogniser(READ)

    answer = await recognise_photo(recogniser, b"bytes", "image/png")

    assert answer == RecognitionResponse(
        title="Owls",
        author="Quill",
        translator="Eve Reed",
        isbn="0306406152",
        language="en",
        model_id="model-a",
    )
    assert recogniser.received == [("image/png", b"bytes")]


async def test_a_read_text_becomes_a_recognition() -> None:
    recogniser = RecordingRecogniser(READ)

    answer = await recognise_text(recogniser, "owls by quill")

    assert isinstance(answer, RecognitionResponse)
    assert recogniser.received == [("text", "owls by quill")]


async def test_an_unavailable_recogniser_gives_no_recognition() -> None:
    recogniser = RecordingRecogniser(ProviderUnavailable())

    assert await recognise_photo(recogniser, b"x", "image/png") == ProviderUnavailable()
    assert await recognise_text(recogniser, "x") == ProviderUnavailable()


async def test_a_read_outside_the_contract_is_unavailable_and_logged_without_content(
    caplog: pytest.LogCaptureFixture,
) -> None:
    recogniser = RecordingRecogniser(
        Read(title="Owls", author=None, translator=None, isbn=None, language=None, model_id="")
    )

    with caplog.at_level("WARNING"):
        answer = await recognise_text(recogniser, "secret text")

    assert answer == ProviderUnavailable()
    assert caplog.records
    assert all("Owls" not in JsonLines().format(record) for record in caplog.records)
