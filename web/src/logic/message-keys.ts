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
  book_cover_unknown: "rejectionBookCoverUnknown",
  book_search_blank: "rejectionBookSearchBlank",
  book_search_too_long: "rejectionBookSearchTooLong",
  book_catalogue_unavailable: "rejectionBookCatalogueUnavailable",
  language_malformed: "rejectionLanguage",
  reading_session_unknown: "rejectionReadingSessionUnknown",
  reading_session_conflict: "rejectionReadingSessionConflict",
  reading_session_not_reading: "rejectionReadingSessionNotReading",
  reading_session_not_awaiting_summary: "rejectionReadingSessionNotAwaitingSummary",
  reading_session_stopped_before_start: "rejectionStoppedBeforeStart",
  summary_blank: "rejectionSummaryBlank",
  summary_too_long: "rejectionSummaryTooLong",
  summary_written_before_stop: "rejectionSummaryBeforeStop",
};

/** The languages that a book form offers, as ISO 639 codes. The core server decides which codes it accepts. */
export const bookLanguages = ["nl", "en", "fr", "de"] as const;

export type BookLanguage = (typeof bookLanguages)[number];

export const languageMessage: Readonly<Record<BookLanguage, MessageKey>> = {
  nl: "languageNl",
  en: "languageEn",
  fr: "languageFr",
  de: "languageDe",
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
      return "tryAgainLater";
  }
}
