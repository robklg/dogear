"""A page reader that asks a model of Anthropic.

One request holds one photo, so the photos of a reading session are read at
the same time. A log line holds a code and the classes of an exception, never
the photo or the text of a page (PRIV-003, PRIV-005).
"""

from collections.abc import Sequence
from typing import override

from anthropic import AnthropicError, AsyncAnthropic, DefaultAsyncHttpxClient, transform_schema
from anthropic.types import JSONOutputFormatParam, MessageParam, TextBlockParam
from pydantic import BaseModel, ValidationError

from dogear_logs.events import get_logger, quiet
from dogear_worker.ports import BrokenOutput, PageReader, PagesRead, ProviderUnavailable
from dogear_worker.providers.anthropic_messages import image_block, is_defect

logger = get_logger(__name__)
# The SDK writes the whole request, photo included, to a debug line.
quiet("anthropic")

DEFAULT_PAGE_MODEL = "claude-haiku-5-5"
# A page takes a few seconds. The SDK asks once more after a busy moment of the
# service, and both requests end before the time limit of a photo.
TIMEOUT_SECONDS = 20.0
RETRIES = 1
# Room for two dense pages and for what the model thinks first.
MAX_TOKENS = 8000

INSTRUCTIONS = (
    "The image is a photo of one or two pages of a book that a child has just read. "
    "Transcribe the body text of each page exactly as printed, in reading order, left page "
    "first. Leave out running heads and page numbers from the text, and give the printed page "
    "number of each page, or null when none is visible or it is a roman numeral. Keep the "
    "line breaks. Never invent or complete text that the image does not show. Read only the "
    "page or the two pages that the photo is of: "
    "leave out a neighbouring page that the edge of the photo cuts off, also the "
    "few words of it that are legible. Include headings and footnotes. When the photo shows "
    "no page of a book, give an empty list. The book is written in the language with the "
    "ISO 639-1 code '{language}'."
)
BROKEN = " Your answer before this one broke these rules: {rules}. Keep them this time."


class TranscribedPage(BaseModel):
    number: int | None
    text: str


class Transcription(BaseModel):
    """The shape of the answer that the model gives."""

    pages: list[TranscribedPage]


FORMAT: JSONOutputFormatParam = {"type": "json_schema", "schema": transform_schema(Transcription)}


class AnthropicPageReader(PageReader):
    def __init__(
        self,
        api_key: str,
        model: str = DEFAULT_PAGE_MODEL,
        http_client: DefaultAsyncHttpxClient | None = None,
    ) -> None:
        self.model: str = model
        self._client: AsyncAnthropic = AsyncAnthropic(
            api_key=api_key, http_client=http_client, max_retries=RETRIES
        )

    @override
    async def read_pages(
        self, content: bytes, media_type: str, language: str, broken: Sequence[str]
    ) -> PagesRead | BrokenOutput | ProviderUnavailable:
        image = image_block(content, media_type)
        if image is None:
            logger.warning("page_reader_media_type_unsupported")
            return ProviderUnavailable()
        text = INSTRUCTIONS.format(language=language)
        if broken:
            text += BROKEN.format(rules="; ".join(broken))
        instructions: TextBlockParam = {"type": "text", "text": text}
        message: MessageParam = {"role": "user", "content": [image, instructions]}
        try:
            # Not `parse`: it fails on a cut answer before the stop reason is known.
            response = await self._client.messages.create(
                model=self.model,
                max_tokens=MAX_TOKENS,
                output_config={"effort": "low", "format": FORMAT},
                messages=[message],
                timeout=TIMEOUT_SECONDS,
            )
        except (AnthropicError, ValueError) as error:
            _log_fault(error)
            return ProviderUnavailable()
        if response.stop_reason == "refusal":
            logger.warning("page_reader_refused")
            return ProviderUnavailable()
        if response.stop_reason != "end_turn":
            return BrokenOutput((f"output: {response.stop_reason}",))
        answer = "".join(block.text for block in response.content if block.type == "text")
        try:
            transcription = Transcription.model_validate_json(answer)
        except ValidationError:
            return BrokenOutput(("output: the JSON of the format",))
        return PagesRead(
            pages=tuple((page.number, page.text) for page in transcription.pages),
            model_id=response.model,
        )


def _log_fault(error: BaseException) -> None:
    if is_defect(error):
        logger.error("page_reader_unavailable", cause=error)
    else:
        logger.warning("page_reader_unavailable", cause=error)
