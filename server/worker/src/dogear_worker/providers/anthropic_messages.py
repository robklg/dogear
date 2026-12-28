"""What the providers that ask a model of Anthropic have in common."""

import base64

from anthropic import APIStatusError
from anthropic.types import ImageBlockParam, Message

from dogear_worker_contract.raw_answer import RAW_ANSWER_MAX_LENGTH, RawAnswer

BAD_REQUEST = 400
TOO_MANY_REQUESTS = 429
INTERNAL_SERVER_ERROR = 500


def image_block(content: bytes, media_type: str) -> ImageBlockParam | None:
    """The photo as a part of a message, or None for a format that no model takes."""
    match media_type:
        case "image/jpeg" | "image/png" | "image/webp":
            return {
                "type": "image",
                "source": {
                    "type": "base64",
                    "media_type": media_type,
                    "data": base64.standard_b64encode(content).decode("ascii"),
                },
            }
        case _:
            return None


def text_of(response: Message) -> str:
    return "".join(block.text for block in response.content if block.type == "text")


def raw_answer_of(response: Message, instructions_version: str) -> RawAnswer:
    """What the model returned, as far as the worker contract holds it."""
    return RawAnswer(
        text=text_of(response)[:RAW_ANSWER_MAX_LENGTH],
        stop_reason=response.stop_reason or "unknown",
        model_id=response.model,
        instructions_version=instructions_version,
    )


def is_defect(error: BaseException) -> bool:
    """A wrong key, an unknown model or a rejected parameter is a defect, not an outage."""
    return (
        isinstance(error, APIStatusError)
        and BAD_REQUEST <= error.status_code < INTERNAL_SERVER_ERROR
        and error.status_code != TOO_MANY_REQUESTS
    )
