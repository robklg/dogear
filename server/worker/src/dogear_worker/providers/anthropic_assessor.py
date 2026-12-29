"""An LLM provider that asks a model of Anthropic.

A log line holds a code and the classes of an exception, never the text of a
passage, a summary or a question (PRIV-003, PRIV-005).
"""

from typing import override

from anthropic import AnthropicError, AsyncAnthropic, DefaultAsyncHttpxClient, transform_schema
from anthropic.types import JSONOutputFormatParam
from pydantic import ValidationError

from dogear_logs.events import get_logger, quiet
from dogear_worker.check_format import Check, CheckWithGeneralWords, CheckWithWords, format_of
from dogear_worker.ports import (
    BrokenOutput,
    CheckWritten,
    LlmProvider,
    ProviderUnavailable,
    QuestionsReworded,
)
from dogear_worker.providers.anthropic_messages import is_defect, raw_answer_of, text_of
from dogear_worker.rewording_instructions import EFFORT as REWORDING_EFFORT
from dogear_worker.rewording_instructions import MAX_TOKENS as REWORDING_MAX_TOKENS
from dogear_worker.rewording_instructions import MODEL, Reworded
from dogear_worker.rewording_instructions import VERSION as REWORDING_VERSION
from dogear_worker.rubrics import DEFAULT_MODEL, EFFORT, MAX_TOKENS, VERSION
from dogear_worker_contract.assessment import AssessmentRequest

logger = get_logger(__name__)
# The SDK writes the whole request to a debug line.
quiet("anthropic")

# The check of a long passage takes most of the time limit of an attempt.
TIMEOUT_SECONDS = 90.0
RETRIES = 1
FORMATS: dict[type[Check], JSONOutputFormatParam] = {
    each: {"type": "json_schema", "schema": transform_schema(each)}
    for each in (Check, CheckWithWords, CheckWithGeneralWords)
}
# One request for a rewording. It ends within the time that the worker waits for it.
REWORDING_TIMEOUT_SECONDS = 20.0
REWORDING_FORMAT: JSONOutputFormatParam = {
    "type": "json_schema",
    "schema": transform_schema(Reworded),
}


class AnthropicAssessor(LlmProvider):
    def __init__(
        self,
        api_key: str,
        model: str = DEFAULT_MODEL,
        http_client: DefaultAsyncHttpxClient | None = None,
        rewording_model: str | None = MODEL,
    ) -> None:
        self.model: str = model
        self.rewording_model: str | None = rewording_model
        self._client: AsyncAnthropic = AsyncAnthropic(
            api_key=api_key, http_client=http_client, max_retries=RETRIES
        )

    @override
    async def check(
        self, request: AssessmentRequest, instructions: str, material: str
    ) -> CheckWritten | BrokenOutput | ProviderUnavailable:
        asked = format_of(request)
        try:
            # Not `parse`: it fails on a cut answer before the stop reason is known.
            response = await self._client.messages.create(
                model=self.model,
                max_tokens=MAX_TOKENS,
                system=instructions,
                messages=[{"role": "user", "content": material}],
                output_config={"effort": EFFORT, "format": FORMATS[asked]},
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
        try:
            written = asked.model_validate_json(text_of(response))
        except ValidationError:
            return BrokenOutput(("output: the JSON of the format",), raw=raw)
        return CheckWritten(check=written, model_id=response.model, raw=raw)

    @override
    async def reword(
        self, instructions: str, material: str
    ) -> QuestionsReworded | BrokenOutput | ProviderUnavailable:
        model = self.rewording_model
        if model is None:
            return ProviderUnavailable()
        try:
            # No retry: a rewording that fails keeps the questions as they were written.
            response = await self._client.with_options(max_retries=0).messages.create(
                model=model,
                max_tokens=REWORDING_MAX_TOKENS,
                system=instructions,
                messages=[{"role": "user", "content": material}],
                output_config={"effort": REWORDING_EFFORT, "format": REWORDING_FORMAT},
                timeout=REWORDING_TIMEOUT_SECONDS,
            )
        except (AnthropicError, ValueError) as error:
            _log_fault(error)
            return ProviderUnavailable()
        raw = raw_answer_of(response, REWORDING_VERSION)
        if response.stop_reason == "refusal":
            logger.warning("llm_provider_refused")
            return ProviderUnavailable(raw=raw)
        if response.stop_reason != "end_turn":
            return BrokenOutput((f"output: {response.stop_reason}",), raw=raw)
        try:
            reworded = Reworded.model_validate_json(text_of(response))
        except ValidationError:
            return BrokenOutput(("output: the JSON of the format",), raw=raw)
        return QuestionsReworded(items=reworded.items, raw=raw)


def _log_fault(error: BaseException) -> None:
    if is_defect(error):
        logger.error("llm_provider_unavailable", cause=error)
    else:
        logger.warning("llm_provider_unavailable", cause=error)
