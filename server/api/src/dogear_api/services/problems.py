"""Refusals as the HTTP contract describes them: a status and a code, never text."""

from collections.abc import Mapping
from typing import Literal

from dogear_api import models
from dogear_api.server import HTTPResult

# Every code that a use case or this package returns. The type checker
# refuses a code that the HTTP contract does not list.
type ProblemCode = Literal[
    "request_malformed",
    "not_signed_in",
    "credentials_rejected",
    "book_title_blank",
    "book_title_too_long",
    "book_author_too_long",
    "book_page_count_out_of_range",
    "book_unknown",
    "book_cover_unknown",
    "book_search_blank",
    "book_search_too_long",
    "book_catalogue_unavailable",
    "language_malformed",
    "reading_session_unknown",
    "reading_session_conflict",
    "reading_session_not_reading",
    "reading_session_not_awaiting_summary",
    "reading_session_stopped_before_start",
    "summary_blank",
    "summary_too_long",
    "summary_written_before_stop",
]

UNAUTHORIZED = 401
NOT_FOUND = 404
SERVICE_UNAVAILABLE = 503
CONFLICT = 409
UNPROCESSABLE = 422

# A code that is absent here is a refusal of the content: 422.
STATUS: Mapping[ProblemCode, int] = {
    "not_signed_in": UNAUTHORIZED,
    "credentials_rejected": UNAUTHORIZED,
    "book_cover_unknown": NOT_FOUND,
    "book_catalogue_unavailable": SERVICE_UNAVAILABLE,
    "reading_session_unknown": NOT_FOUND,
    "reading_session_conflict": CONFLICT,
    "reading_session_not_reading": CONFLICT,
    "reading_session_not_awaiting_summary": CONFLICT,
}


def refused(code: ProblemCode) -> HTTPResult[models.Problem]:
    return HTTPResult(STATUS.get(code, UNPROCESSABLE), models.Problem(code=code))
