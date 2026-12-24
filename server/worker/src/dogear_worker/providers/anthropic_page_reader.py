"""A page reader that asks a model of Anthropic.

One request holds one photo, so the photos of a reading session are read at
the same time. A log line holds a code and the classes of an exception, never
the photo or the text of a page (PRIV-003, PRIV-005).
"""

from collections.abc import Sequence
from typing import Annotated, override

from anthropic import AnthropicError, AsyncAnthropic, DefaultAsyncHttpxClient, transform_schema
from anthropic.types import JSONOutputFormatParam, MessageParam, TextBlockParam
from pydantic import BaseModel, Field, ValidationError

from dogear_logs.events import get_logger, quiet
from dogear_worker.ports import BrokenOutput, PageRead, PageReader, PagesRead, ProviderUnavailable
from dogear_worker.providers.anthropic_messages import image_block, is_defect
from dogear_worker_contract.page_reading import Framing, Legibility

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
    "no page of a book, give an empty list. When the photo shows two facing pages, give "
    "both, also when one of them holds only a picture or nothing: its text is then empty. "
    "Never describe a picture. The book is written in the language with the "
    "ISO 639-1 code '{language}'. "
    "Then judge each page that you transcribed. A neighbouring page is not judged and not "
    "transcribed: leave it out. The framing of a page is 'whole' when all text of the "
    "page is in the photo, also when the edge of the paper is not, or when the page holds a "
    "picture or little text; 'partial' when lines above or below are outside the photo and "
    "each line in the photo is complete; 'clipped' when the edge of the photo cuts words or "
    "letters off its lines. Its legibility is 'clear' when you can read every word in the "
    "photo; 'partly' when you cannot read a few words, for instance under a finger or in a "
    "glare; 'poor' when you cannot read many words."
)
FRAMINGS: tuple[Framing, ...] = ("whole", "partial", "clipped")
LEGIBILITIES: tuple[Legibility, ...] = ("clear", "partly", "poor")
JUDGEMENT_RULES = {
    "framing": "framing: one of 'whole', 'partial' or 'clipped'",
    "legibility": "legibility: one of 'clear', 'partly' or 'poor'",
}
BROKEN = " Your answer before this one broke these rules: {rules}. Keep them this time."


# The schema carries this docstring to the model, so a change to it changes the instructions.
class TranscribedPage(BaseModel):
    """The model judges a page after it transcribed it, so the order of the fields matters.

    The schema names the values of a judgement. The worker contract checks them, so that a
    model that breaks them is told which ones exist.
    """

    number: int | None
    text: str
    framing: Annotated[str, Field(json_schema_extra={"enum": list(FRAMINGS)})]
    legibility: Annotated[str, Field(json_schema_extra={"enum": list(LEGIBILITIES)})]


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
        except ValidationError as error:
            missing = {each["loc"][-1] for each in error.errors() if each["type"] == "missing"}
            rules = (rule for name, rule in JUDGEMENT_RULES.items() if name in missing)
            return BrokenOutput(("output: the JSON of the format", *rules))
        return PagesRead(
            pages=tuple(
                PageRead(
                    number=page.number,
                    text=page.text,
                    framing=page.framing,
                    legibility=page.legibility,
                )
                for page in transcription.pages
            ),
            model_id=response.model,
        )


def _log_fault(error: BaseException) -> None:
    if is_defect(error):
        logger.error("page_reader_unavailable", cause=error)
    else:
        logger.warning("page_reader_unavailable", cause=error)
