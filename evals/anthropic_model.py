"""The models of Anthropic."""

from typing import override

import httpx2
from anthropic import (
    APIConnectionError,
    APIStatusError,
    AsyncAnthropic,
    DefaultAsyncHttpxClient,
    omit,
    transform_schema,
)
from anthropic.types import ImageBlockParam, TextBlockParam
from pydantic import BaseModel, ValidationError

from dogear_worker.providers.anthropic_messages import image_block
from evals.models import Model, Reply, Request, Status

# A long answer of a large model, with room to spare.
TIMEOUT_SECONDS = 300.0
# The session asks again, so that it counts each request that is sent.
RETRIES = 0
# Time-out, conflict and too many requests: the service did no work.
PASSING = frozenset({408, 409, 429})
INTERNAL_SERVER_ERROR = 500
NEVER_SENT = (httpx2.ConnectError, httpx2.ConnectTimeout)
STOPPED: dict[str, Status] = {
    "end_turn": "ok",
    "refusal": "refused",
    "schema_enforcement_failed": "malformed",
}


class _Detail(BaseModel):
    message: str


class _ErrorBody(BaseModel):
    error: _Detail


def _said(error: APIStatusError) -> str:
    """The status of an error, with the reason that the service gives, if any."""
    try:
        reason = _ErrorBody.model_validate(error.body).error.message
    except ValidationError:
        return f"HTTP {error.status_code}"
    return f"HTTP {error.status_code}: {reason}"


class AnthropicModel(Model):
    def __init__(self, api_key: str, http_client: DefaultAsyncHttpxClient | None = None) -> None:
        self._client: AsyncAnthropic = AsyncAnthropic(
            api_key=api_key, http_client=http_client, max_retries=RETRIES
        )

    @override
    async def ask(self, request: Request) -> Reply:
        content: str | list[ImageBlockParam | TextBlockParam] = request.content
        if request.image is not None:
            # The photo first and the text after it, as the worker sends them.
            image = image_block(request.image, request.media_type)
            if image is None:
                return Reply("rejected", stop_reason="no model takes this format of photo")
            content = [image, {"type": "text", "text": request.content}]
        try:
            # Not `parse`: it fails on a cut answer before the stop reason is known.
            response = await self._client.messages.create(
                model=request.model,
                max_tokens=request.max_tokens,
                system=request.instructions or omit,
                messages=[{"role": "user", "content": content}],
                output_config={
                    "effort": request.effort,
                    "format": {"type": "json_schema", "schema": transform_schema(request.answer)},
                },
                timeout=TIMEOUT_SECONDS,
            )
        except APIConnectionError as error:
            # What may have arrived may be paid for.
            never_sent = isinstance(error.__cause__, NEVER_SENT)
            return Reply("service_error" if never_sent else "timed_out")
        except APIStatusError as error:
            # A wrong key, an unknown model or a rejected parameter fails every request.
            passing = error.status_code in PASSING or error.status_code >= INTERNAL_SERVER_ERROR
            status: Status = "service_error" if passing else "rejected"
            return Reply(status, stop_reason=_said(error))
        stop_reason = response.stop_reason or ""
        status = STOPPED.get(stop_reason, "cut")
        if not response.model.startswith(request.model):
            status = "other_model"
        return Reply(
            status=status,
            text="".join(block.text for block in response.content if block.type == "text"),
            served_model=response.model,
            stop_reason=stop_reason,
            input_tokens=response.usage.input_tokens,
            output_tokens=response.usage.output_tokens,
        )
