"""A page break checker that asks a model of Anthropic.

A log line holds a code and the classes of an exception, never the text of a
page (PRIV-003, PRIV-005).
"""

from typing import override

from anthropic import AnthropicError, AsyncAnthropic, DefaultAsyncHttpxClient, transform_schema
from anthropic.types import JSONOutputFormatParam
from pydantic import ValidationError

from dogear_logs.events import get_logger, quiet
from dogear_worker.page_break_instructions import (
    DEFAULT_MODEL,
    EFFORT,
    MAX_TOKENS,
    PageBreakAnswer,
)
from dogear_worker.ports import BreakChecked, BrokenOutput, PageBreakChecker, ProviderUnavailable
from dogear_worker.providers.anthropic_messages import is_defect

logger = get_logger(__name__)
# The SDK writes the whole request to a debug line.
quiet("anthropic")

# The slowest answer of the evaluation took 4.2 seconds. A reader waits for the check.
TIMEOUT_SECONDS = 6.0
RETRIES = 1
FORMAT: JSONOutputFormatParam = {
    "type": "json_schema",
    "schema": transform_schema(PageBreakAnswer),
}


class AnthropicPageBreakChecker(PageBreakChecker):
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
    async def check_break(
        self, instructions: str, material: str
    ) -> BreakChecked | BrokenOutput | ProviderUnavailable:
        try:
            # Not `parse`: it fails on a cut answer before the stop reason is known.
            response = await self._client.messages.create(
                model=self.model,
                max_tokens=MAX_TOKENS,
                system=instructions,
                messages=[{"role": "user", "content": material}],
                output_config={"effort": EFFORT, "format": FORMAT},
                timeout=TIMEOUT_SECONDS,
            )
        except (AnthropicError, ValueError) as error:
            _log_fault(error)
            return ProviderUnavailable()
        if response.stop_reason == "refusal":
            logger.warning("page_break_checker_refused")
            return ProviderUnavailable()
        if response.stop_reason != "end_turn":
            return BrokenOutput((f"output: {response.stop_reason}",))
        answer = "".join(block.text for block in response.content if block.type == "text")
        try:
            checked = PageBreakAnswer.model_validate_json(answer)
        except ValidationError:
            return BrokenOutput(("output: the JSON of the format",))
        return BreakChecked(answer=checked.answer, model_id=response.model)


def _log_fault(error: BaseException) -> None:
    if is_defect(error):
        logger.error("page_break_checker_unavailable", cause=error)
    else:
        logger.warning("page_break_checker_unavailable", cause=error)
