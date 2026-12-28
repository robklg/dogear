"""An underline finder that asks a model of Anthropic.

A log line holds a code and the classes of an exception, never the photo or a
word of it (PRIV-003, PRIV-005).
"""

from typing import override

from anthropic import AnthropicError, AsyncAnthropic, DefaultAsyncHttpxClient, transform_schema
from anthropic.types import JSONOutputFormatParam, MessageParam, TextBlockParam
from pydantic import ValidationError

from dogear_logs.events import get_logger, quiet
from dogear_worker.ports import BrokenOutput, ProviderUnavailable, UnderlineFinder, WordsFound
from dogear_worker.providers.anthropic_messages import (
    image_block,
    is_defect,
    raw_answer_of,
    text_of,
)
from dogear_worker.underline_instructions import (
    DEFAULT_MODEL,
    EFFORT,
    MAX_TOKENS,
    UNDERLINES,
    VERSION,
    UnderlineAnswer,
)

logger = get_logger(__name__)
# The SDK writes the whole request, photo included, to a debug line.
quiet("anthropic")

# A photo waits, so one request and no second one.
TIMEOUT_SECONDS = 17.0
RETRIES = 0
FORMAT: JSONOutputFormatParam = {
    "type": "json_schema",
    "schema": transform_schema(UnderlineAnswer),
}


class AnthropicUnderlineFinder(UnderlineFinder):
    def __init__(
        self,
        api_key: str,
        model: str = DEFAULT_MODEL,
        http_client: DefaultAsyncHttpxClient | None = None,
    ) -> None:
        self.model: str = model
        self._client: AsyncAnthropic = AsyncAnthropic(
            api_key=api_key, http_client=http_client, max_retries=RETRIES
        )

    @override
    async def find_underlines(
        self, content: bytes, media_type: str
    ) -> WordsFound | BrokenOutput | ProviderUnavailable:
        image = image_block(content, media_type)
        if image is None:
            logger.warning("underline_finder_media_type_unsupported")
            return ProviderUnavailable()
        instructions: TextBlockParam = {"type": "text", "text": UNDERLINES}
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
            logger.warning("underline_finder_refused")
            return ProviderUnavailable(raw=raw)
        if response.stop_reason != "end_turn":
            return BrokenOutput((f"output: {response.stop_reason}",), raw=raw)
        try:
            words = UnderlineAnswer.model_validate_json(text_of(response)).words
        except ValidationError:
            return BrokenOutput(("output: the JSON of the format",), raw=raw)
        return WordsFound(words=tuple(words), model_id=response.model, raw=raw)


def _log_fault(error: BaseException) -> None:
    if is_defect(error):
        logger.error("underline_finder_unavailable", cause=error)
    else:
        logger.warning("underline_finder_unavailable", cause=error)
