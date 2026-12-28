"""An LLM provider that asks a model of Anthropic.

A log line holds a code and the classes of an exception, never the text of a
passage, a summary or a question (PRIV-003, PRIV-005).
"""

from typing import override

from anthropic import AnthropicError, AsyncAnthropic, DefaultAsyncHttpxClient, transform_schema
from anthropic.types import JSONOutputFormatParam
from pydantic import ValidationError

from dogear_logs.events import get_logger, quiet
from dogear_worker.check_format import Check, CheckWithWords
from dogear_worker.ports import BrokenOutput, CheckWritten, LlmProvider, ProviderUnavailable
from dogear_worker.providers.anthropic_messages import is_defect, raw_answer_of, text_of
from dogear_worker.rubrics import DEFAULT_MODEL, EFFORT, MAX_TOKENS, VERSION
from dogear_worker_contract.assessment import AssessmentRequest

logger = get_logger(__name__)
# The SDK writes the whole request to a debug line.
quiet("anthropic")

# The check of a long passage takes most of the time limit of an attempt.
TIMEOUT_SECONDS = 90.0
RETRIES = 1
FORMAT: JSONOutputFormatParam = {"type": "json_schema", "schema": transform_schema(Check)}
FORMAT_WITH_WORDS: JSONOutputFormatParam = {
    "type": "json_schema",
    "schema": transform_schema(CheckWithWords),
}


class AnthropicAssessor(LlmProvider):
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
    async def check(
        self, request: AssessmentRequest, instructions: str, material: str
    ) -> CheckWritten | BrokenOutput | ProviderUnavailable:
        try:
            # Not `parse`: it fails on a cut answer before the stop reason is known.
            response = await self._client.messages.create(
                model=self.model,
                max_tokens=MAX_TOKENS,
                system=instructions,
                messages=[{"role": "user", "content": material}],
                output_config={
                    "effort": EFFORT,
                    "format": FORMAT_WITH_WORDS if request.words else FORMAT,
                },
                timeout=TIMEOUT_SECONDS,
            )
        except (AnthropicError, ValueError) as error:
            _log_fault(error)
            return ProviderUnavailable()
        raw = raw_answer_of(response, VERSION)
        if response.stop_reason == "refusal":
            logger.warning("llm_provider_refused")
            return ProviderUnavailable(raw=raw)
        if response.stop_reason != "end_turn":
            return BrokenOutput((f"output: {response.stop_reason}",), raw=raw)
        asked = CheckWithWords if request.words else Check
        try:
            written = asked.model_validate_json(text_of(response))
        except ValidationError:
            return BrokenOutput(("output: the JSON of the format",), raw=raw)
        return CheckWritten(check=written, model_id=response.model, raw=raw)


def _log_fault(error: BaseException) -> None:
    if is_defect(error):
        logger.error("llm_provider_unavailable", cause=error)
    else:
        logger.warning("llm_provider_unavailable", cause=error)
