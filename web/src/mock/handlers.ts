// The mock API: the handlers that are generated from the HTTP contract. Where
// their random data would contradict a request, a handler before them answers
// as the core server does.
import type { RequestHandler } from "msw";

import {
  getAddBookMockHandler,
  getAddBookResponseMock,
  getAnswerQuestionMockHandler,
  getAnswerQuestionResponseMock,
  getStateReadingTimeMockHandler,
  getStateReadingTimeResponseMock,
  getCompleteWithoutSummaryMockHandler,
  getCompleteWithoutSummaryResponseMock,
  getDogearMock,
  getGetAccountMockHandler,
  getGetAccountResponseMock,
  getGetBalanceMockHandler,
  getAskChallengeMockHandler,
  getBuyThemeMockHandler,
  getListThemesMockHandler,
  getGetBookProgressMockHandler,
  getGetReadingSessionMockHandler,
  getGetReadingSessionResponseMock,
  getGetReadingOfReaderMockHandler,
  getGetReadingSessionOfReaderMockHandler,
  getGetStatisticsMockHandler,
  getGetStatisticsOfReaderMockHandler,
  getListBooksOfReaderMockHandler,
  getListReadingSessionsOfReaderMockHandler,
  getSuggestWordsMockHandler,
  getListUnknownWordsMockHandler,
  getListBookmarksMockHandler,
  getListBookmarksResponseMock,
  getListUnfinishedReadingSessionsMockHandler,
  getListUnfinishedReadingSessionsResponseMock,
  getListAccountsMockHandler,
  getListAccountsResponseMock,
  getListBooksMockHandler,
  getListBooksResponseMock,
  getListFinishedBooksMockHandler,
  getRecogniseBookPhotoMockHandler,
  getRecogniseBookPhotoResponseMock,
  getRecogniseTextMockHandler,
  getRecogniseTextResponseMock,
  getSearchBooksMockHandler,
  getSearchBooksResponseMock,
  getSetAppLanguageMockHandler,
  getSetAppLanguageResponseMock,
  getSetBookLanguagesMockHandler,
  getSetBookLanguagesResponseMock,
  getSetTierMockHandler,
  getSetTierResponseMock,
  getSetGoalsMockHandler,
  getSetGoalsResponseMock,
  getSetThemeMockHandler,
  getSetThemeResponseMock,
  getSignInMockHandler,
  getSignInResponseMock,
  getStartReadingSessionMockHandler,
  getStartReadingSessionResponseMock,
  getStopReadingMockHandler,
  getStopReadingResponseMock,
  getRecordTimerMockHandler,
  getRecordTimerResponseMock,
  getListDaysReadMockHandler,
  getSubmitSummaryMockHandler,
  getSubmitSummaryResponseMock,
} from "../api/generated/client.msw";

// A random language is no code of ISO 639-1.
const LANGUAGE = "en";
const LANGUAGES = { bookLanguages: [LANGUAGE], appLanguage: LANGUAGE };
// A random goal is no skill, and a reader without a goal sees the onboarding.
const ACCOUNT = { ...LANGUAGES, goals: ["comprehension"] };

// A random key of a part does not match its pattern.
const EARNED = { points: 40, parts: [{ key: "reading", points: 40 }] };

/** A random reading session or bookmark, with what it earned where it tells that. */
function withEarned<Data extends { earned?: unknown }>(data: Data): Data {
  return data.earned === undefined ? data : { ...data, earned: EARNED };
}

/**
 * A random reading session without what only the answer to a parent holds: the core server sends it nowhere else.
 * A random one breaks the contract in some runs.
 */
function asToItsReader<Data extends { book?: unknown; day?: unknown; unknownWords?: unknown }>(data: Data): Data {
  const own = { ...data };
  delete own.book;
  delete own.day;
  delete own.unknownWords;
  return own;
}

const BOOK = { id: "00000000-0000-4000-8000-000000000001", title: "The Fox and the Crow", language: LANGUAGE };

/** A random account without its theme, so that the device decides. */
function withoutTheme<Data extends { theme?: string }>(account: Data): Data {
  const plain = { ...account };
  delete plain.theme;
  return plain;
}

export function mockApiHandlers(): RequestHandler[] {
  return [
    // A random tier would change what the app asks of a reader from run to run.
    getSignInMockHandler(() => withoutTheme(getSignInResponseMock({ ...ACCOUNT, tier: "navigator" }))),
    getGetAccountMockHandler(() => withoutTheme(getGetAccountResponseMock({ ...ACCOUNT, tier: "navigator" }))),
    getListAccountsMockHandler(() => ({
      accounts: getListAccountsResponseMock().accounts.map((account) => withoutTheme({ ...account, ...ACCOUNT })),
    })),
    getSetBookLanguagesMockHandler(() => withoutTheme(getSetBookLanguagesResponseMock(ACCOUNT))),
    getSetAppLanguageMockHandler(() => withoutTheme(getSetAppLanguageResponseMock(ACCOUNT))),
    getSetTierMockHandler(() => withoutTheme(getSetTierResponseMock(ACCOUNT))),
    getSetGoalsMockHandler(() => withoutTheme(getSetGoalsResponseMock(ACCOUNT))),
    getSetThemeMockHandler(() => withoutTheme(getSetThemeResponseMock(ACCOUNT))),
    getCompleteWithoutSummaryMockHandler(({ params }) => ({
      ...asToItsReader(getCompleteWithoutSummaryResponseMock()),
      id: params.readingSessionId,
    })),
    // Before the handler of a reading session, whose path matches this one too. A random book has no language.
    getGetReadingSessionOfReaderMockHandler(({ params }) => ({
      id: params.readingSessionId,
      bookId: BOOK.id,
      state: "completed",
      startedAt: "2026-03-14T10:00:00.000Z",
      stoppedAt: "2026-03-14T10:20:00.000Z",
      day: "2026-03-14",
      book: { ...BOOK, hasCover: false },
    })),
    // Random days and languages are none. Before the books and the unfinished reading sessions of the account,
    // whose paths match these too.
    getListBooksOfReaderMockHandler({ books: [] }),
    getListReadingSessionsOfReaderMockHandler({ readingSessions: [], more: false }),
    // A random whole number is beyond the 32 bits of a page count, and a random
    // identifier does not match the pattern of a cover.
    getListBooksMockHandler(() => ({
      books: getListBooksResponseMock().books.map((book) => ({ ...book, language: LANGUAGE, pageCount: 48 })),
    })),
    getAddBookMockHandler(() => getAddBookResponseMock({ language: LANGUAGE, pageCount: 48 })),
    // A random text does not match the pattern of a key.
    getGetBookProgressMockHandler({ statistics: [{ key: "reading_sessions", value: 1 }] }),
    getListBookmarksMockHandler(() => ({ bookmarks: getListBookmarksResponseMock().bookmarks.map(withEarned) })),
    getListUnfinishedReadingSessionsMockHandler(() => ({
      readingSessions: getListUnfinishedReadingSessionsResponseMock().readingSessions.map((session) =>
        asToItsReader(withEarned(session)),
      ),
    })),
    getGetReadingSessionMockHandler(() => asToItsReader(withEarned(getGetReadingSessionResponseMock()))),
    // A random balance is in the hundred millions.
    getGetBalanceMockHandler({ points: 240 }),
    // A random theme is none that the app knows.
    getListThemesMockHandler({ points: 240, themes: [{ theme: "meadow", owned: false, price: 700 }] }),
    getBuyThemeMockHandler({ points: 240, themes: [{ theme: "meadow", owned: true, price: 700 }] }),
    // A random challenge is of no kind that the app knows: there is none.
    getAskChallengeMockHandler({}),
    // Random words are no words, and no page of a random collection ends.
    getSuggestWordsMockHandler({ underlined: ["beak"], suggested: ["flattery"] }),
    getListUnknownWordsMockHandler({ words: [], total: 0, learned: 0 }),
    // A random language is no code of ISO 639-1, and random days fill no year.
    // Before the statistics of the account, whose path matches this one too.
    getGetStatisticsOfReaderMockHandler({ readingSessions: [] }),
    getGetReadingOfReaderMockHandler({ days: [] }),
    getGetStatisticsMockHandler({ readingSessions: [] }),
    // No random book is finished: it would stand on a shelf of no book.
    getListFinishedBooksMockHandler({ finishedBooks: [] }),
    getSearchBooksMockHandler(() => ({
      more: false,
      candidates: getSearchBooksResponseMock().candidates.map((candidate) => ({
        ...candidate,
        language: LANGUAGE,
        pageCount: 48,
        otherPageCounts: [52],
        coverId: "8461797",
      })),
    })),
    // A random language is no code of ISO 639-1.
    getRecogniseBookPhotoMockHandler(() => getRecogniseBookPhotoResponseMock({ language: LANGUAGE })),
    getRecogniseTextMockHandler(() => getRecogniseTextResponseMock({ language: LANGUAGE })),
    // The answer to a write names the reading session of the request.
    getStartReadingSessionMockHandler(({ params }) => ({
      ...asToItsReader(getStartReadingSessionResponseMock()),
      id: params.readingSessionId,
    })),
    getStopReadingMockHandler(({ params }) => ({
      ...asToItsReader(getStopReadingResponseMock()),
      id: params.readingSessionId,
    })),
    getRecordTimerMockHandler(({ params }) => ({
      ...asToItsReader(getRecordTimerResponseMock()),
      id: params.readingSessionId,
    })),
    // Random days fill no year.
    getListDaysReadMockHandler({ days: [] }),
    getSubmitSummaryMockHandler(({ params }) => ({
      ...asToItsReader(getSubmitSummaryResponseMock()),
      id: params.readingSessionId,
    })),
    getAnswerQuestionMockHandler(({ params }) => ({
      ...asToItsReader(getAnswerQuestionResponseMock()),
      id: params.readingSessionId,
    })),
    getStateReadingTimeMockHandler(({ params }) => ({
      ...asToItsReader(getStateReadingTimeResponseMock()),
      id: params.readingSessionId,
    })),
    ...getDogearMock(),
  ];
}
