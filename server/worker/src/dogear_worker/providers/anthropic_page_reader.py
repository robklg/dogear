"""A page reader that asks a model of Anthropic.

One request holds one photo, so the photos of a reading session are read at
the same time. A log line holds a code and the classes of an exception, never
the photo or the text of a page (PRIV-003, PRIV-005).
"""

from collections.abc import Sequence
from typing import override

from anthropic import AnthropicError, AsyncAnthropic, DefaultAsyncHttpxClient, transform_schema
from anthropic.types import JSONOutputFormatParam, MessageParam, TextBlockParam
from pydantic import ValidationError

from dogear_logs.events import get_logger, quiet
from dogear_worker.page_instructions import (
    EFFORT,
    JUDGEMENT_RULES,
    MAX_TOKENS,
    VERSION,
    Transcription,
    instructions_for,
)
from dogear_worker.ports import BrokenOutput, PageRead, PageReader, PagesRead, ProviderUnavailable
from dogear_worker.providers.anthropic_messages import (
    image_block,
    is_defect,
    raw_answer_of,
    text_of,
)

logger = get_logger(__name__)
# The SDK writes the whole request, photo included, to a debug line.
quiet("anthropic")

DEFAULT_PAGE_MODEL = "claude-haiku-5-5"
# A page takes a few seconds. The SDK asks once more after a busy moment of the
# service, and both requests end before the time limit of a photo.
TIMEOUT_SECONDS = 20.0
RETRIES = 1
BROKEN = " Your answer before this one broke these rules: {rules}. Keep them this time."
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
        text = instructions_for(language)
        if broken:
            text += BROKEN.format(rules="; ".join(broken))
        instructions: TextBlockParam = {"type": "text", "text": text}
        message: MessageParam = {"role": "user", "content": [image, instructions]}
        try:
            # Not `parse`: it fails on a cut answer before the stop reason is known.
            response = await self._client.messages.create(
                model=self.model,
                max_tokens=MAX_TOKENS,
                output_config={"effort": EFFORT, "format": FORMAT},
                messages=[message],
                timeout=TIMEOUT_SECONDS,
            )
        except (AnthropicError, ValueError) as error:
            _log_fault(error)
            return ProviderUnavailable()
        raw = raw_answer_of(response, VERSION)
        if response.stop_reason == "refusal":
            logger.warning("page_reader_refused")
            return ProviderUnavailable(raw=raw)
        if response.stop_reason != "end_turn":
            return BrokenOutput((f"output: {response.stop_reason}",), raw=raw)
        try:
            transcription = Transcription.model_validate_json(text_of(response))
        except ValidationError as error:
            missing = {each["loc"][-1] for each in error.errors() if each["type"] == "missing"}
            rules = (rule for name, rule in JUDGEMENT_RULES.items() if name in missing)
            return BrokenOutput(("output: the JSON of the format", *rules), raw=raw)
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
            raw=raw,
        )


def _log_fault(error: BaseException) -> None:
    if is_defect(error):
        logger.error("page_reader_unavailable", cause=error)
    else:
        logger.warning("page_reader_unavailable", cause=error)
