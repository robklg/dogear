import pytest
from pydantic import ValidationError

from dogear_worker_contract.book_recognition import (
    PHOTO_BASE64_MAX_LENGTH,
    PHOTO_RECOGNITION_PATH,
    TEXT_RECOGNITION_MAX_LENGTH,
    TEXT_RECOGNITION_PATH,
    PhotoRecognitionRequest,
    RecognitionResponse,
    TextRecognitionRequest,
)
from dogear_worker_contract.problem import Problem

PHOTO = PhotoRecognitionRequest(photo="aGVsbG8=", media_type="image/jpeg")
RESPONSE = RecognitionResponse(
    title="A Tale of Three Owls",
    author="Ada Quill",
    translator=None,
    isbn=None,
    language="en",
    model_id="m",
)


def test_the_paths_of_the_recognitions_are_fixed() -> None:
    assert PHOTO_RECOGNITION_PATH == "/photo-recognitions"
    assert TEXT_RECOGNITION_PATH == "/text-recognitions"


def test_a_photo_of_two_megabytes_fits_in_base64() -> None:
    assert PHOTO_BASE64_MAX_LENGTH == 2_796_204


@pytest.mark.requirement("PRIV-002")
def test_the_recognition_messages_carry_nothing_about_the_reader() -> None:
    assert set(PhotoRecognitionRequest.model_fields) == {"photo", "media_type"}
    assert set(TextRecognitionRequest.model_fields) == {"text"}
    assert set(RecognitionResponse.model_fields) == {
        "title",
        "author",
        "translator",
        "isbn",
        "language",
        "model_id",
    }


def test_the_messages_survive_the_wire() -> None:
    text = TextRecognitionRequest(text="owls by quill")

    assert PhotoRecognitionRequest.model_validate_json(PHOTO.model_dump_json()) == PHOTO
    assert TextRecognitionRequest.model_validate_json(text.model_dump_json()) == text
    assert RecognitionResponse.model_validate_json(RESPONSE.model_dump_json()) == RESPONSE


@pytest.mark.requirement("PRIV-002")
@pytest.mark.parametrize(
    ("message", "body"),
    [
        (PhotoRecognitionRequest, '{"photo": "aGk=", "media_type": "image/png", "reader": "r"}'),
        (TextRecognitionRequest, '{"text": "owls", "account": "a"}'),
        (
            RecognitionResponse,
            '{"title":null,"author":null,"isbn":null,"language":null,"model_id":"m","household":"h"}',
        ),
    ],
)
def test_a_recognition_message_with_an_unknown_field_is_refused(
    message: type[PhotoRecognitionRequest | TextRecognitionRequest | RecognitionResponse],
    body: str,
) -> None:
    with pytest.raises(ValidationError, match="extra_forbidden"):
        _ = message.model_validate_json(body)


@pytest.mark.parametrize(
    "photo",
    [
        {"photo": "", "media_type": "image/jpeg"},
        {"photo": "a" * (PHOTO_BASE64_MAX_LENGTH + 1), "media_type": "image/jpeg"},
        {"photo": "aGk=", "media_type": "image/gif"},
    ],
)
def test_a_photo_request_outside_the_bounds_is_refused(photo: dict[str, str]) -> None:
    with pytest.raises(ValidationError):
        _ = PhotoRecognitionRequest.model_validate(photo)


def test_the_largest_photo_request_is_accepted() -> None:
    request = PhotoRecognitionRequest(photo="a" * PHOTO_BASE64_MAX_LENGTH, media_type="image/webp")

    assert len(request.photo) == PHOTO_BASE64_MAX_LENGTH


@pytest.mark.parametrize("text", ["", "a" * (TEXT_RECOGNITION_MAX_LENGTH + 1)])
def test_a_text_request_outside_the_bounds_is_refused(text: str) -> None:
    with pytest.raises(ValidationError):
        _ = TextRecognitionRequest(text=text)


def test_a_refused_recognition_message_keeps_its_content_out_of_the_error() -> None:
    with pytest.raises(ValidationError) as error:
        _ = TextRecognitionRequest(text="owl " * TEXT_RECOGNITION_MAX_LENGTH)

    assert "owl" not in str(error.value)


@pytest.mark.parametrize(
    "response",
    [
        '{"title": 5, "author": null, "isbn": null, "language": null, "model_id": "m"}',
        '{"title": null, "author": null, "isbn": null, "language": null, "model_id": ""}',
        '{"title": null, "author": null, "isbn": null, "language": null}',
    ],
)
def test_a_recognition_response_that_breaks_the_contract_is_refused(response: str) -> None:
    with pytest.raises(ValidationError):
        _ = RecognitionResponse.model_validate_json(response)


def test_the_recogniser_refusal_is_a_code() -> None:
    problem = Problem(code="recogniser_unavailable")

    assert Problem.model_validate_json(problem.model_dump_json()) == problem
