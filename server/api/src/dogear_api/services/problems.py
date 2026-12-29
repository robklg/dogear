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
    "book_not_owned",
    "book_read_too_much",
    "book_cover_unknown",
    "book_search_blank",
    "book_search_too_long",
    "book_search_page_out_of_range",
    "book_search_author_too_long",
    "book_catalogue_unavailable",
    "book_photo_too_large",
    "book_photo_malformed",
    "book_not_recognised",
    "book_recognition_unavailable",
    "language_malformed",
    "book_languages_empty",
    "book_languages_too_many",
    "book_languages_repeated",
    "not_a_parent",
    "account_not_found",
    "account_not_a_reader",
    "birth_date_out_of_range",
    "reading_session_completed_before_stop",
    "reading_session_unknown",
    "reading_session_conflict",
    "reading_session_discarded",
    "reading_session_completed",
    "reading_session_not_reading",
    "reading_session_not_awaiting_summary",
    "reading_session_stopped_before_start",
    "reading_intervals_out_of_order",
    "summary_blank",
    "summary_too_long",
    "summary_written_before_stop",
    "reading_session_not_stopped",
    "scan_conflict",
    "scans_too_many",
    "page_photo_too_large",
    "page_photo_malformed",
    "page_not_recognised",
    "page_reading_unavailable",
    "reading_session_not_completed",
    "retelling_unavailable",
    "question_unknown",
    "question_answered",
    "reading_time_too_long",
    "goals_empty",
    "challenge_unknown",
    "challenge_answered",
    "challenge_replaced",
    "theme_owned",
    "theme_not_for_sale",
    "balance_too_low",
    "theme_not_owned",
]

UNAUTHORIZED = 401
FORBIDDEN = 403
NOT_FOUND = 404
SERVICE_UNAVAILABLE = 503
CONFLICT = 409
UNPROCESSABLE = 422

# A code that is absent here is a refusal of the content: 422.
STATUS: Mapping[ProblemCode, int] = {
    "not_signed_in": UNAUTHORIZED,
    "credentials_rejected": UNAUTHORIZED,
    "not_a_parent": FORBIDDEN,
    "account_not_found": NOT_FOUND,
    "book_cover_unknown": NOT_FOUND,
    "book_not_owned": CONFLICT,
    "book_read_too_much": CONFLICT,
    "book_catalogue_unavailable": SERVICE_UNAVAILABLE,
    "book_recognition_unavailable": SERVICE_UNAVAILABLE,
    "reading_session_unknown": NOT_FOUND,
    "reading_session_conflict": CONFLICT,
    "reading_session_discarded": CONFLICT,
    "reading_session_completed": CONFLICT,
    "reading_session_not_reading": CONFLICT,
    "reading_session_not_awaiting_summary": CONFLICT,
    "reading_session_not_stopped": CONFLICT,
    "scan_conflict": CONFLICT,
    "page_reading_unavailable": SERVICE_UNAVAILABLE,
    "reading_session_not_completed": CONFLICT,
    "retelling_unavailable": SERVICE_UNAVAILABLE,
    "question_unknown": NOT_FOUND,
    "question_answered": CONFLICT,
    "challenge_unknown": NOT_FOUND,
    "challenge_answered": CONFLICT,
    "challenge_replaced": CONFLICT,
    "theme_owned": CONFLICT,
    "theme_not_for_sale": CONFLICT,
    "balance_too_low": CONFLICT,
    "theme_not_owned": CONFLICT,
}


def refused(code: ProblemCode) -> HTTPResult[models.Problem]:
    return HTTPResult(STATUS.get(code, UNPROCESSABLE), models.Problem(code=code))
