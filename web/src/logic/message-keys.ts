// Which message says what the logic knows. The catalogs under src/messages
// hold the text.
import type { MessageKey } from "../messages";
import type { Answer, RejectionCode } from "./ports";

export const rejectionMessage: Readonly<Record<RejectionCode, MessageKey>> = {
  request_malformed: "rejectionRequestMalformed",
  credentials_rejected: "rejectionCredentials",
  book_title_blank: "rejectionBookTitleBlank",
  book_title_too_long: "rejectionBookTitleTooLong",
  book_author_too_long: "rejectionBookAuthorTooLong",
  book_page_count_out_of_range: "rejectionBookPageCount",
  book_unknown: "rejectionBookUnknown",
  book_not_owned: "rejectionBookNotOwned",
  book_read_too_much: "rejectionBookReadTooMuch",
  book_cover_unknown: "rejectionBookCoverUnknown",
  book_search_blank: "rejectionBookSearchBlank",
  book_search_too_long: "rejectionBookSearchTooLong",
  book_search_page_out_of_range: "rejectionBookSearchPage",
  book_search_author_too_long: "rejectionBookSearchAuthorTooLong",
  book_catalogue_unavailable: "rejectionBookCatalogueUnavailable",
  book_photo_too_large: "rejectionBookPhotoTooLarge",
  book_photo_malformed: "rejectionBookPhotoMalformed",
  book_not_recognised: "rejectionBookNotRecognised",
  book_recognition_unavailable: "rejectionBookRecognitionUnavailable",
  language_malformed: "rejectionLanguage",
  book_languages_empty: "rejectionBookLanguagesEmpty",
  book_languages_too_many: "rejectionBookLanguagesTooMany",
  book_languages_repeated: "rejectionBookLanguagesRepeated",
  not_a_parent: "rejectionNotAParent",
  account_not_found: "rejectionAccountNotFound",
  account_not_a_reader: "rejectionAccountNotAReader",
  birth_date_out_of_range: "rejectionBirthDate",
  reading_session_completed_before_stop: "rejectionCompletedBeforeStop",
  reading_session_unknown: "rejectionReadingSessionUnknown",
  reading_session_conflict: "rejectionReadingSessionConflict",
  reading_session_discarded: "rejectionReadingSessionDiscarded",
  reading_session_completed: "rejectionReadingSessionCompleted",
  reading_session_not_reading: "rejectionReadingSessionNotReading",
  reading_session_not_awaiting_summary: "rejectionReadingSessionNotAwaitingSummary",
  reading_session_stopped_before_start: "rejectionStoppedBeforeStart",
  summary_blank: "rejectionSummaryBlank",
  summary_too_long: "rejectionSummaryTooLong",
  summary_written_before_stop: "rejectionSummaryBeforeStop",
  reading_session_not_stopped: "rejectionReadingSessionNotStopped",
  reading_intervals_out_of_order: "rejectionReadingIntervalsOutOfOrder",
  scan_conflict: "rejectionScanConflict",
  scans_too_many: "rejectionScansTooMany",
  page_photo_too_large: "rejectionPagePhotoTooLarge",
  page_photo_malformed: "rejectionPagePhotoMalformed",
  page_not_recognised: "rejectionPageNotRecognised",
  page_reading_unavailable: "rejectionPageReadingUnavailable",
  reading_session_not_completed: "rejectionReadingSessionNotCompleted",
  retelling_unavailable: "rejectionRetellingUnavailable",
  question_unknown: "rejectionQuestionUnknown",
  question_answered: "rejectionQuestionAnswered",
  reading_time_too_long: "rejectionReadingTimeTooLong",
  goals_empty: "rejectionGoalsEmpty",
  challenge_unknown: "rejectionChallengeUnknown",
  challenge_answered: "rejectionChallengeAnswered",
  challenge_replaced: "rejectionChallengeReplaced",
  theme_owned: "rejectionThemeOwned",
  theme_not_for_sale: "rejectionThemeNotForSale",
  balance_too_low: "rejectionBalanceTooLow",
  theme_not_owned: "rejectionThemeNotOwned",
};

/** What to tell a person whose request the core server did not confirm, or null when it did. */
export function failureMessage(answer: Answer<unknown>): MessageKey | null {
  switch (answer.kind) {
    case "confirmed":
      return null;
    case "rejected":
      return rejectionMessage[answer.code];
    case "notSignedIn":
    case "unreachable":
    case "failed":
      return "tryAgainLater";
  }
}
