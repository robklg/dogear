"""The book recognitions of the worker at its boundary: the worker contract over HTTP."""

import base64
import json
from typing import override

import httpx
import pytest

from dogear_worker.app import build_app
from dogear_worker.ports import ProviderUnavailable, Read, Recogniser
from dogear_worker.providers.fixed import FixedProvider
from dogear_worker.providers.fixed_recogniser import FIXED_READ, FixedRecogniser
from dogear_worker.providers.no_recogniser import NoRecogniser
from dogear_worker_contract.book_recognition import (
    PHOTO_RECOGNITION_PATH,
    TEXT_RECOGNITION_PATH,
    PhotoRecognitionRequest,
    RecognitionResponse,
    TextRecognitionRequest,
)

JSON = {"content-type": "application/json"}
PHOTO = b"\xff\xd8\xff-photo"
PHOTO_REQUEST = PhotoRecognitionRequest(
    photo=base64.b64encode(PHOTO).decode(), media_type="image/jpeg"
)


def worker(recogniser: Recogniser) -> httpx.AsyncClient:
    transport = httpx.ASGITransport(app=build_app(FixedProvider(), recogniser))
    return httpx.AsyncClient(transport=transport, base_url="http://worker.test")


async def post(recogniser: Recogniser, path: str, body: str) -> httpx.Response:
    async with worker(recogniser) as client:
        return await client.post(path, content=body, headers=JSON)


class Recording(Recogniser):
    def __init__(self) -> None:
        self.photos: list[tuple[bytes, str]] = []

    @override
    async def read_photo(self, content: bytes, media_type: str) -> Read | ProviderUnavailable:
        self.photos.append((content, media_type))
        return FIXED_READ

    @override
    async def read_text(self, text: str) -> Read | ProviderUnavailable:
        return FIXED_READ


async def test_the_fixed_recogniser_answers_a_photo_with_the_invented_book() -> None:
    response = await post(
        FixedRecogniser(), PHOTO_RECOGNITION_PATH, PHOTO_REQUEST.model_dump_json()
    )

    assert response.status_code == httpx.codes.OK
    assert RecognitionResponse.model_validate_json(response.content) == RecognitionResponse(
        title="A Tale of Three Owls",
        author="Ada Quill",
        translator=None,
        isbn=None,
        language="en",
        model_id="fixed",
    )


async def test_the_fixed_recogniser_answers_a_text_with_the_invented_book() -> None:
    body = TextRecognitionRequest(text="owls by quill").model_dump_json()

    response = await post(FixedRecogniser(), TEXT_RECOGNITION_PATH, body)

    assert response.status_code == httpx.codes.OK
    assert response.json()["title"] == "A Tale of Three Owls"


async def test_the_recogniser_receives_the_bytes_and_the_media_type_of_the_photo() -> None:
    recogniser = Recording()

    _ = await post(recogniser, PHOTO_RECOGNITION_PATH, PHOTO_REQUEST.model_dump_json())

    assert recogniser.photos == [(PHOTO, "image/jpeg")]


@pytest.mark.parametrize("path", [PHOTO_RECOGNITION_PATH, TEXT_RECOGNITION_PATH])
async def test_a_recogniser_of_none_makes_the_worker_unavailable(path: str) -> None:
    body = (
        PHOTO_REQUEST if path == PHOTO_RECOGNITION_PATH else TextRecognitionRequest(text="owls")
    ).model_dump_json()

    response = await post(NoRecogniser(), path, body)

    assert response.status_code == httpx.codes.SERVICE_UNAVAILABLE
    assert response.json() == {"code": "recogniser_unavailable"}


@pytest.mark.parametrize(
    ("path", "body"),
    [
        (PHOTO_RECOGNITION_PATH, json.dumps({})),
        (
            PHOTO_RECOGNITION_PATH,
            json.dumps({"photo": "!!not base64!!", "media_type": "image/png"}),
        ),
        (PHOTO_RECOGNITION_PATH, json.dumps({"photo": "aGk=", "media_type": "image/gif"})),
        (TEXT_RECOGNITION_PATH, json.dumps({"text": ""})),
        (TEXT_RECOGNITION_PATH, json.dumps({"text": 5})),
        (TEXT_RECOGNITION_PATH, "not json"),
    ],
)
async def test_a_request_outside_the_contract_is_answered_with_a_code(path: str, body: str) -> None:
    response = await post(FixedRecogniser(), path, body)

    assert response.status_code == httpx.codes.UNPROCESSABLE_ENTITY
    assert response.json() == {"code": "request_malformed"}
