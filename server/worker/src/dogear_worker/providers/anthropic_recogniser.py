"""A recogniser that asks a model of Anthropic.

A photo or a text goes to the model with instructions, and the model answers
in the shape of ``Recognition``. A log line holds a code and the classes of
an exception, never the photo, the text or the answer (PRIV-003, PRIV-005).
"""

import base64
from typing import Literal, override

from anthropic import AnthropicError, APIStatusError, AsyncAnthropic, DefaultAsyncHttpxClient
from anthropic.types import ImageBlockParam, MessageParam, TextBlockParam, ThinkingConfigParam
from pydantic import BaseModel

from dogear_logs.events import get_logger, quiet
from dogear_worker.ports import ProviderUnavailable, Read, Recogniser

logger = get_logger(__name__)
# The SDK writes the whole request, photo included, to a debug line, which
# ANTHROPIC_LOG=debug or a debug level of the root logger switches on.
quiet("anthropic")

DEFAULT_PHOTO_MODEL = "claude-sonnet-5-5"
DEFAULT_TEXT_MODEL = "claude-haiku-5-5"
# The worker gives up before the core server (20 s) and the browser (25 s).
PHOTO_TIMEOUT_SECONDS = 18.0
TEXT_TIMEOUT_SECONDS = 5.0
MAX_TOKENS = 300
SONNET_5_5_PREFIX = "claude-sonnet-5-5"
BAD_REQUEST = 400
TOO_MANY_REQUESTS = 429
INTERNAL_SERVER_ERROR = 500

PHOTO_INSTRUCTIONS = (
    "The image shows a book, usually its cover or its back cover. Read the title, the author, "
    "the translator, the ISBN and the language of the book. Read the ISBN from the digits "
    "printed near the barcode, not from the bars. When a 13-digit ISBN starting with 978 or 979 "
    "is printed, give that one. Give the digits only. Read the author as the cover prints it. "
    "Read the translator from a phrase such as 'vertaald door', 'translated by' or "
    "'übersetzt von'. Give the language of the book as a code of ISO 639-1. Leave a field null "
    "when the image does not show it. Never invent a value."
)
TEXT_INSTRUCTIONS = (
    "The text below is what a person typed to search for a book. Split it into the title and "
    "the author of the book. When the text is an ISBN, give it as the ISBN, as digits only. "
    "Give the language of the book as a code of ISO 639-1 only when the text makes it clear. "
    "Leave a field null when the text does not hold it. Never invent a value."
)


class Recognition(BaseModel):
    """The shape of the answer that the model gives."""

    title: str | None
    author: str | None
    translator: str | None
    isbn: str | None
    language: str | None


class AnthropicRecogniser(Recogniser):
    def __init__(
        self,
        api_key: str,
        photo_model: str = DEFAULT_PHOTO_MODEL,
        text_model: str = DEFAULT_TEXT_MODEL,
        http_client: DefaultAsyncHttpxClient | None = None,
    ) -> None:
        self.photo_model: str = photo_model
        self.text_model: str = text_model
        # The time limits are the budget of a request, so the SDK does not retry.
        self._client: AsyncAnthropic = AsyncAnthropic(
            api_key=api_key, http_client=http_client, max_retries=0
        )

    @override
    async def read_photo(self, content: bytes, media_type: str) -> Read | ProviderUnavailable:
        kind = _image_type(media_type)
        if kind is None:
            logger.warning("recogniser_media_type_unsupported")
            return ProviderUnavailable()
        image: ImageBlockParam = {
            "type": "image",
            "source": {
                "type": "base64",
                "media_type": kind,
                "data": base64.standard_b64encode(content).decode("ascii"),
            },
        }
        instructions: TextBlockParam = {"type": "text", "text": PHOTO_INSTRUCTIONS}
        message: MessageParam = {"role": "user", "content": [image, instructions]}
        return await self._read(message, self.photo_model, PHOTO_TIMEOUT_SECONDS)

    @override
    async def read_text(self, text: str) -> Read | ProviderUnavailable:
        message: MessageParam = {
            "role": "user",
            "content": [{"type": "text", "text": f"{TEXT_INSTRUCTIONS}\n\n{text}"}],
        }
        return await self._read(message, self.text_model, TEXT_TIMEOUT_SECONDS)

    async def _read(
        self, message: MessageParam, model: str, seconds: float
    ) -> Read | ProviderUnavailable:
        try:
            response = await self._client.messages.parse(
                model=model,
                max_tokens=MAX_TOKENS,
                thinking=_thinking_of(model),
                output_config={"effort": "low"},
                messages=[message],
                output_format=Recognition,
                timeout=seconds,
            )
            if response.stop_reason == "refusal":
                logger.warning("recogniser_refused")
                return ProviderUnavailable()
            recognition = response.parsed_output
        except (AnthropicError, ValueError) as error:
            _log_fault(error)
            return ProviderUnavailable()
        if recognition is None:
            logger.warning("recogniser_answer_outside_schema")
            return ProviderUnavailable()
        return Read(
            title=recognition.title,
            author=recognition.author,
            translator=recognition.translator,
            isbn=recognition.isbn,
            language=recognition.language,
            model_id=response.model,
        )


def _thinking_of(model: str) -> ThinkingConfigParam:
    """Sonnet 5.5 answers a request with thinking disabled with a 400; it takes between_tools.

    The family is matched by prefix, so a dated name of the model is matched too.
    """
    if model.startswith(SONNET_5_5_PREFIX):
        return {"type": "between_tools"}
    return {"type": "disabled"}


def _log_fault(error: BaseException) -> None:
    refused = (
        isinstance(error, APIStatusError)
        and BAD_REQUEST <= error.status_code < INTERNAL_SERVER_ERROR
        and error.status_code != TOO_MANY_REQUESTS
    )
    if refused:
        # A wrong key, an unknown model or a rejected parameter is a defect, not an outage.
        logger.error("recogniser_unavailable", cause=error)
    else:
        logger.warning("recogniser_unavailable", cause=error)


def _image_type(media_type: str) -> Literal["image/jpeg", "image/png", "image/webp"] | None:
    match media_type:
        case "image/jpeg" | "image/png" | "image/webp":
            return media_type
        case _:
            return None
