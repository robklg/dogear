"""The recognition of one book from a photo or a text."""

from pydantic import ValidationError

from dogear_logs.events import get_logger
from dogear_worker.ports import ProviderUnavailable, Read, Recogniser
from dogear_worker_contract.book_recognition import RecognitionResponse

logger = get_logger(__name__)


def recognition_of(answer: Read | ProviderUnavailable) -> RecognitionResponse | ProviderUnavailable:
    if not isinstance(answer, Read):
        return answer
    try:
        return RecognitionResponse(
            title=answer.title,
            author=answer.author,
            translator=answer.translator,
            isbn=answer.isbn,
            language=answer.language,
            model_id=answer.model_id,
        )
    except ValidationError as error:
        logger.warning("recogniser_answer_outside_contract", cause=error)
        return ProviderUnavailable()


async def recognise_photo(
    recogniser: Recogniser, content: bytes, media_type: str
) -> RecognitionResponse | ProviderUnavailable:
    return recognition_of(await recogniser.read_photo(content, media_type))


async def recognise_text(
    recogniser: Recogniser, text: str
) -> RecognitionResponse | ProviderUnavailable:
    return recognition_of(await recogniser.read_text(text))
