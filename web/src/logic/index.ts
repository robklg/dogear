// The logic of the browser app, as the components and main.tsx use it.
import { computed, effect, signal, type ReadonlySignal } from "@preact/signals";

import { createQuiz, submissionToRead, submittedShown, type Quiz } from "./quiz";
import type { AppLanguageEditor } from "./app-language";
import type { BookLanguagesEditor } from "./book-languages";
import { createOnboarding, type Onboarding } from "./onboarding";
import { createSettings, type Settings } from "./settings";
import { skillsOf } from "./skills";
import { isTheme, type Theme } from "./themes";
import { createBookmarks, type Bookmarks } from "./bookmarks";
import { createBookProgress, type BookProgress } from "./book-progress";
import { createBooks, type Books } from "./books";
import { createBalance, type Balance } from "./balance";
import { createChallenge, type ChallengeState } from "./challenge";
import { createThemeShop, type ThemeShop } from "./theme-shop";
import { createFaultNotices, type FaultNotices } from "./faults";
import { createFinishedBooks, type FinishedBooks } from "./finished-books";
import { createSpines, type Spines } from "./spines";
import { createStatisticsOverTime, type StatisticsOverTime } from "./statistics-over-time";
import { createHousehold, type Household } from "./household";
import { createKeptCovers } from "./kept-covers";
import { createAverageChoice } from "./average-choice";
import { createReaderGraphs, type ReaderGraphs } from "./reader-graphs";
import { createReaderOverview, type ReaderOverview } from "./reader-overview";
import type { LanguageCode } from "./languages";
import { isLocale, locale, type PlainSentence } from "../messages";
import { createPageNote } from "./next-page";
import { createReadingCamera, type ReadingCamera } from "./reading-camera";
import { createCollection, type Collection } from "./collection";
import { createWordNaming, type WordNaming } from "./word-naming";
import { createNavigation, type Navigation, type Route } from "./navigation";
import { createChosenReader } from "./chosen-reader";
import { createChosenReaderBook } from "./chosen-reader-book";
import { createReaderBooks, type KnownBooks, type ReaderBooks } from "./reader-books";
import { createReaderBookSessions, createReaderDays, type ReaderSessions } from "./reader-sessions";
import { createChosenReaderSession } from "./chosen-reader-session";
import { createReaderSession, type ReaderSession } from "./reader-session";
import { createProgress, type JustFinished, type Progress } from "./progress";
import { createBehind } from "./behind";
import { confirmedMomentsOf } from "./device-record";
import { createCelebration, type Celebration } from "./celebration";
import { hasAverages } from "./graphs";
import { createBookDeletion, type BookDeletion } from "./book-deletion";
import { createScanning, type Scanning } from "./scanning";
import { bookIdOf, type Screen } from "./screen";
import type {
  Api,
  BrowserHistory,
  Clock,
  CoverPixels,
  CoverStore,
  Covers,
  KeyValueStorage,
  PhotoScaler,
  PhotoStore,
  ReadingSessionReads,
  Scheduler,
  UuidSource,
} from "./ports";
import { createReading, recordKey, version1Key, type Owner, type Reading } from "./reading";
import { ACCOUNT_KEY, createSignIn, type SignIn } from "./sign-in";
import { asksSummary, canSkipSummary } from "./tiers";
import { createSignInForm, type SignInForm } from "./sign-in-form";
import { createSignOut, type SignOut } from "./sign-out";
import { createUnfinished, type Unfinished } from "./unfinished";
import { createUnsaved, type Unsaved } from "./unsaved";
import { createView, householdRoutes, type UnknownSession, type View } from "./view";
import { createTimeEditor, type TimeEditor } from "./reading-time";

export type { Quiz, QuizState, ShownFinding, ShownOption, ShownQuestion } from "./quiz";
export type { Line } from "./progress";
export { scoreOf, type ShownScore } from "./score";
export type { Balance } from "./balance";
export type { ChallengeState } from "./challenge";
export { bookLineOf, booksLineOf, submittedLineOf, viewOf } from "./challenge-view";
export type { ChallengeView, KnownChallenge, UsualNumber } from "./challenge-view";
export type { TimePanel, TimeShown } from "./reading-time";
export type { Bookmarks, ShownBookmark } from "./bookmarks";
export type { ReadingCamera } from "./reading-camera";
export type { BookProgress } from "./book-progress";
export type { Celebration, ShownCelebration } from "./celebration";
export { bookStatistics, celebrationStatistics, finishedBookStatistics, statisticsOf } from "./statistics";
export { colourOfTitle, lookOf, thicknessOf } from "./spine";
export { shownOverTime, type ShownGraph, type ShownOverTime, type StatisticsOverTime } from "./statistics-over-time";
export type { Mark, Point, ShownLine } from "./graphs";
export type { Bars, ShownWeeks } from "./weeks";
export type { DayRead, ReadingSessionStatistics, UnknownWord } from "./ports";
export type { FinishedBooks, ShownFinishedBook } from "./finished-books";
export type { SpineShown, Spines } from "./spines";
export type { ShownStatistic } from "./statistics";
export type { BookForm, Books } from "./books";
export type { AuthorChip, BookSearch, CandidateChoice } from "./book-search";
export { faultOf, faults, reportFault, takeFaults } from "./faults";
export { attemptOptional, attemptStorage } from "./stored";
export type { Fault, FaultNotices } from "./faults";
export type { DeviceReadingSession, PendingWrite, Rejection } from "./device-record";
export { flagOf } from "./flags";
export { everyLanguage, languageCodeOf, languageName, languageOfApp } from "./languages";
export type { Language, LanguageCode } from "./languages";
export { rejectionMessage } from "./message-keys";
export { appLanguageChoices, type AppLanguageEditor } from "./app-language";
export type { BookLanguagesEditor } from "./book-languages";
export type { Household, Member, ParentMember, ReaderMember } from "./household";
export type { ReaderGraphs } from "./reader-graphs";
export { shownReaderBook, type ReaderBooks, type ShownFigure, type ShownReaderBook } from "./reader-books";
export {
  shownBookSessions,
  shownReaderDays,
  type Earlier,
  type ReaderSessions,
  type ShownDay,
  type ShownDays,
  type ShownSession,
} from "./reader-sessions";
export type { BookOfReader, ReadingSessionOfReader } from "./ports";
export { wordingAbout } from "./wording";
export {
  shownReaderSession,
  type ReaderSession,
  type SessionRoute,
  type ShownReaderSession,
  type ShownSessionOption,
  type ShownSessionQuestion,
  type ShownSessionWord,
} from "./reader-session";
export type { ReadingSessionInFull } from "./ports";
export { shownOverview, type ReaderOverview, type ShownOverview } from "./reader-overview";
export type { GoalsEditor } from "./goals-editor";
export type { Onboarding } from "./onboarding";
export { settingIds, settingQuestions, type SettingId, type Settings } from "./settings";
export { skills, type Skill } from "./skills";
export { freeThemes, labelOfTheme, themes, type Theme } from "./themes";
export type { ThemeCard, ThemeShop, ThemeState } from "./theme-shop";
export type { ThemeEditor } from "./theme-editor";
export type { TierEditor } from "./tier-editor";
export type {
  Account,
  AccountApi,
  Answer,
  Api,
  BrowserHistory,
  Book,
  BookApi,
  Candidate,
  Challenge,
  ChallengeChoice,
  WordQuestion,
  CandidatePage,
  Clock,
  CoverPixels,
  CoverStore,
  Covers,
  Credentials,
  HistoryEntry,
  KeyValueStorage,
  NewBook,
  Photo,
  PhotoScaler,
  PhotoStore,
  Recognition,
  ProblemCode,
  ReadingSessionReads,
  ReadingSessionWrites,
  RecordedReadingSession,
  RejectionCode,
  Scheduler,
  UuidSource,
} from "./ports";
export type { Reading } from "./reading";
export type { Sentence } from "../messages";
export type { CameraNote, StripItem } from "./scanning";
export type { Gap } from "./missing-pages";
export type { Progress } from "./progress";
export type { PagePhoto, Scanning } from "./scanning";
export type { Selected, Selecting } from "./selecting";
export { placedRegion, shareOfPoint, type Corner } from "./photo-part";
export type { PhotoPart, Quarters, Region } from "./ports";
export type { Navigation, Route } from "./navigation";
export { sessionScreens, type Screen } from "./screen";
export { MOST_WORDS_NAMED, LONGEST_WORD } from "./unknown-words";
export type { WordChip, WordChips, WordNaming } from "./word-naming";
export type { Collection, CollectionWord, ShownCollection } from "./collection";
export type { SignIn, SignInState } from "./sign-in";
export type { SignInForm } from "./sign-in-form";
export type { SignOut } from "./sign-out";
export { uuidSource, type RandomSource } from "./uuid";
export type { Unfinished, UnfinishedSession } from "./unfinished";
export type { Unsaved, UnsavedSession } from "./unsaved";
export type { View } from "./view";

export interface LogicPorts {
  readonly api: Api;
  /** Where the browser finds the covers of books and of candidates. */
  readonly covers: Covers;
  /** Scales the photo of a cover before it is sent. */
  readonly photos: PhotoScaler;
  /** Keeps the photos of pages across a reload. */
  readonly photoStore: PhotoStore;
  /** Keeps the covers of the books for use without the core server. */
  readonly coverStore: CoverStore;
  /** Reads the pixels of a cover, for the colour of its spine. */
  readonly coverPixels: CoverPixels;
  readonly storage: KeyValueStorage;
  /** The history of the browser, where the screens that a person chose have their paths. */
  readonly history: BrowserHistory;
  readonly clock: Clock;
  readonly scheduler: Scheduler;
  readonly newId: UuidSource;
  /** The language of the app that the browser asks for. An account can choose another. */
  readonly bookLanguage: LanguageCode;
  /** Load the page again. The app starts from the state on the device. */
  readonly reload: () => void;
}

export interface Logic {
  readonly signIn: SignIn;
  readonly signInForm: SignInForm;
  readonly signOut: SignOut;
  /** The language of the app: that of the account, and else that of the browser. */
  readonly appLanguage: ReadonlySignal<LanguageCode>;
  readonly reading: Reading;
  readonly books: Books;
  /** The book languages of the signed-in account. */
  readonly bookLanguages: BookLanguagesEditor;
  /** The app language of the signed-in account. */
  readonly appLanguageEditor: AppLanguageEditor;
  /** The editor of each setting of the signed-in account. */
  readonly settings: Settings;
  readonly onboarding: Onboarding;
  /** The theme of the account that the device shows, or null where the device decides. */
  readonly theme: ReadonlySignal<Theme | null>;
  /** The accounts of the household, for a parent. */
  readonly household: Household;
  /** What a parent sees first of the reading of the chosen reader. */
  readonly readerOverview: ReaderOverview;
  /** The graphs of the chosen reader, for a parent. */
  readonly readerGraphs: ReaderGraphs;
  /** The days of the chosen reader, on their screen. */
  readonly readerDays: ReaderSessions;
  /** The books of the chosen reader, and the chosen one among them. */
  readonly readerBooks: ReaderBooks;
  /** The reading sessions in the chosen book of the chosen reader. */
  readonly readerBookSessions: ReaderSessions;
  /** One handed-in reading session of the chosen reader. */
  readonly readerSession: ReaderSession;
  /** The score and the questions of a handed-in reading session. */
  readonly quiz: Quiz;
  /** The field in which a reader types their reading time. */
  readonly timeEditor: TimeEditor;
  /** The photos of the pages of the reading session. */
  readonly scanning: Scanning;
  /** What the camera for pages says to go on with: the likely next page, or where the reader started. */
  readonly pageNote: ReadonlySignal<PlainSentence | null>;
  /** The camera for pages while the reader reads. */
  readonly readingCamera: ReadingCamera;
  /** What the reader read, and the finished book. */
  readonly progress: Progress;
  readonly deletion: BookDeletion;
  /** The reading sessions that the core server has not saved. */
  readonly unsaved: Unsaved;
  /** The reading sessions that the reader can go on with. */
  readonly unfinished: Unfinished;
  /** Where the reader is in the current book. */
  readonly bookmarks: Bookmarks;
  /** What the reader put into the book that the screen shows. */
  readonly bookProgress: BookProgress;
  /** The two shelves of the books screen. */
  readonly finishedBooks: FinishedBooks;
  /** The celebration of a finished book. */
  readonly celebration: Celebration;
  /** How the spine of each book looks. */
  readonly spines: Spines;
  /** What the account has earned and not spent, and its streak. */
  readonly balance: Balance;
  /** The further themes: what each takes, and buying one. */
  readonly themeShop: ThemeShop;
  /** The challenge of the account. */
  readonly challenge: ChallengeState;
  /** The graphs of the account over a year. */
  readonly statisticsOverTime: StatisticsOverTime;
  /** The unknown words that a reader names after the photos. */
  readonly wordNaming: WordNaming;
  /** The unknown words of the account. */
  readonly collection: Collection;
  /** What to tell the person about the faults of this page. */
  readonly faults: FaultNotices;
  readonly view: View;
  /** The screens that a person chose, and the history of the browser. */
  readonly navigation: Navigation;
  /**
   * Ask who is signed in, send the pending writes and repeat the reads that
   * wait: at the start of the app and when the network returns.
   */
  readonly wake: () => Promise<void>;
  /**
   * Take over what another tab of the browser stored under the key. With a
   * null key, take over the whole storage: it was cleared, or the page missed
   * the changes of other tabs.
   */
  readonly storageChanged: (key: string | null) => Promise<void>;
}

export function createLogic(ports: LogicPorts): Logic {
  const { api, storage, clock, scheduler, newId } = ports;
  const signIn = createSignIn({ api, storage, scheduler });
  const navigation = createNavigation(ports.history);
  // Until the core server has said who is signed in, the device shows the
  // record of the account that signed in last, and sends nothing.
  const owner = computed<Owner | null>(() => {
    const state = signIn.state.value;
    switch (state.kind) {
      case "signedIn":
        return { accountId: state.account.id, maySend: true };
      case "unknown":
        return state.lastAccount === null ? null : { accountId: state.lastAccount.id, maySend: false };
      case "signedOut":
        return null;
    }
  });
  // While the core server confirms the sign-in once more, what the account of the device holds counts.
  const deviceAccount = computed(() => {
    const state = signIn.state.value;
    return state.kind === "signedIn" ? state.account : state.kind === "unknown" ? state.lastAccount : null;
  });
  // The goals of the shown reading session and the tier that the account has now. `reading` is
  // made below, and is read only once it is.
  const tier = computed(() => deviceAccount.value?.tier ?? "navigator");
  /** Whether the shown reading session is one whose skipped summary the reader can still write. */
  const isSkipped = computed(() => {
    const shown = reading.session.value;
    return shown.kind === "submitted" && shown.draft !== undefined;
  });
  const summaryAsked = computed((): boolean => {
    const shown = reading.session.value;
    const held = shown.kind === "none" ? undefined : reading.sessions.value.find(({ id }) => id === shown.id);
    // A summary that was asked once stays asked, whatever tier the account has now.
    return isSkipped.value || asksSummary(tier.value, held?.goals ?? []);
  });
  const summarySkippable = computed(
    () => isSkipped.value || (summaryAsked.value && canSkipSummary(tier.value)),
  );
  // A language that the app has no text for counts as none.
  const appLanguage = computed(() => {
    const chosen = deviceAccount.value?.appLanguage;
    return chosen !== undefined && isLocale(chosen) ? chosen : ports.bookLanguage;
  });
  const reading = createReading({
    summaryAsked,
    goals: computed(() => skillsOf(deviceAccount.value?.goals ?? [])),
    writes: api,
    storage,
    clock,
    scheduler,
    newId,
    owner,
    onNotSignedIn: signIn.expire,
    onDiscarded: (id) => {
      scanning.discard(id);
    },
  });

  const signedInAccount = computed(() => {
    const state = signIn.state.value;
    return state.kind === "signedIn" ? state.account : null;
  });
  const signedInAccountId = computed(() => signedInAccount.value?.id ?? null);
  const keptCovers = createKeptCovers({ api, store: ports.coverStore });
  const bookLanguagesOfAccount = computed(() => deviceAccount.value?.bookLanguages ?? []);
  const books = createBooks({
    api,
    covers: ports.covers,
    photos: ports.photos,
    storage,
    clock,
    scheduler,
    formLanguage: appLanguage,
    bookLanguages: bookLanguagesOfAccount,
    accountId: signedInAccountId,
    shownAccountId: computed(() => owner.value?.accountId ?? null),
    unanswered: signIn.unanswered,
    keepCovers: (bookIds) => void keptCovers.keep(bookIds),
    keptCovers: keptCovers.held,
    signedOut: computed(() => signIn.state.value.kind === "signedOut"),
    onNotSignedIn: signIn.expire,
    onCandidateChosen: () => {
      navigation.open("checkBook");
    },
    // A reader who left the form while the core server answered stays where they are.
    onBookAdded: () => {
      if (navigation.route.peek() === "checkBook") {
        navigation.home();
      }
    },
  });
  // The book that a reader starts is the one that the books screen offers next.
  reading.session.subscribe((session) => {
    if (session.kind === "reading") {
      books.choose(session.bookId);
    }
  });
  // The answer to a read tells what the core server lacks of a reading session
  // that it had confirmed. An answer that crossed a write says nothing of now.
  const reads: ReadingSessionReads = {
    getReadingSession: async (id) => {
      // The step stays "stop" while a list of reading intervals is confirmed, so the moments count too.
      const confirmed = (): string | undefined => {
        const held = reading.sessions.peek().find((session) => session.id === id);
        return held === undefined ? undefined : `${held.confirmed} ${String(confirmedMomentsOf(held))}`;
      };
      const before = confirmed();
      const answer = await api.getReadingSession(id);
      if (before === confirmed()) {
        if (answer.kind === "rejected" && answer.code === "reading_session_unknown") {
          reading.sendAgain(id, "start");
        } else if (answer.kind === "confirmed") {
          reading.compare(id, answer.data);
        }
      }
      return answer;
    },
  };
  const scanning = createScanning({
    api: { scanPages: api.scanPages, removeScan: api.removeScan, ...reads },
    scheduler,
    photos: ports.photos,
    store: ports.photoStore,
    session: reading.session,
    aside: reading.aside,
    unstopped: reading.unstopped,
    flush: reading.flush,
    sendAgain: reading.sendAgain,
    newId,
    clock: ports.clock,
    account: reading.accountId,
    sender: computed(() => (owner.value?.maySend === true ? owner.value.accountId : null)),
    onNotSignedIn: signIn.expire,
  });
  // A photo that waits may need its reading session sent again, so the device keeps both. The store
  // tells of the photos that another tab took.
  async function forgetFinished(): Promise<void> {
    const stored = await scanning.storedSessions();
    const withPhotos = new Set([...stored, ...(scanning.waitingSessions.peek() ?? [])]);
    // Recorded before the reading session is forgotten, so its questions are still made.
    reading.completePages(withPhotos, appLanguage.peek());
    reading.forgetFinished(withPhotos);
  }
  effect(() => {
    const withPhotos = scanning.waitingSessions.value;
    const due = [...reading.finished.value, ...reading.untold.value];
    if (withPhotos !== null && due.some((id) => !withPhotos.has(id))) {
      void forgetFinished();
    }
  });
  const bookmarks = createBookmarks({
    api,
    storage,
    scheduler,
    reading,
    books,
    navigation,
    language: appLanguage,
    waitingSessions: scanning.waitingSessions,
    sending: scanning.sending,
    maySend: computed(() => owner.value?.maySend === true),
    signedOut: computed(() => signIn.state.value.kind === "signedOut"),
    onNotSignedIn: signIn.expire,
  });
  // Made before the reads that take it, so it has seen a change before they ask.
  const behind = createBehind({ reading, waitingSessions: scanning.waitingSessions });
  const finishedBooks = createFinishedBooks({
    behind,
    api,
    storage,
    scheduler,
    reading,
    books,
    stops: bookmarks.stops,
    maySend: computed(() => owner.value?.maySend === true),
    signedOut: computed(() => signIn.state.value.kind === "signedOut"),
    onNotSignedIn: signIn.expire,
  });
  const spines = createSpines({ pixels: ports.coverPixels, books });
  // Opened from the books, the questions screen is of the reading session of the current book.
  // Everything else is of the submitted one.
  const quizSessionId = computed(() => {
    const isOfBook = navigation.route.value === "questions" && submittedShown(reading.session.value) === null;
    return isOfBook
      ? bookmarks.readingSessionId.value
      : submissionToRead(reading.session.value, reading.pendingWrites.value);
  });
  const quiz = createQuiz({
    titleOf: books.titleOf,
    languageOf: books.languageOf,
    reads,
    scheduler,
    readingSessionId: quizSessionId,
    isTelling: computed(() => {
      const id = quizSessionId.value;
      const waiting = scanning.waitingSessions.value;
      const isDue = reading.untold.value.some((untold) => untold === id && waiting?.has(untold) !== true);
      return isDue || reading.pendingWrites.value.some((write) => write.kind === "pagesComplete" && write.readingSessionId === id);
    }),
    answered: reading.answered,
    answer: reading.answer,
    unsent: computed(() => reading.answered.value.length + reading.unsentTimes.value.length),
    takenTime: reading.takenTime,
    maySend: computed(() => owner.value?.maySend === true),
    onNotSignedIn: signIn.expire,
  });
  // A photo that is answered or removed late changes the words of a reading session that was asked
  // for before. Each is asked for as it comes, so the words count up while the reader waits.
  let told = 0;
  scanning.changes.subscribe((changes) => {
    if (changes > told) {
      told = changes;
      void quiz.refresh();
    }
  });
  const sender = computed(() => owner.value?.maySend === true);

  const settings = createSettings({
    api,
    account: deviceAccount,
    accountId: () => signedInAccount.peek()?.id ?? null,
    fallback: appLanguage,
    // `themeShop` is made below, and is read only once it is.
    ownedThemes: computed(() => themeShop.owned.value),
    onConfirmed: signIn.accountChanged,
    onNotSignedIn: signIn.expire,
  });
  const onboarding = createOnboarding({ signIn: signIn.state, settings });
  // Read for the account that the device shows, so also before the sign-in is confirmed.
  const chosenReader = createChosenReader({ storage, accountId: computed(() => owner.value?.accountId ?? null) });
  const household = createHousehold({
    api,
    unanswered: signIn.unanswered,
    fallback: appLanguage,
    chosen: chosenReader,
    onChosen: () => {
      navigation.open("householdReader");
    },
    onNotSignedIn: signIn.expire,
  });
  const chosenReaderBook = createChosenReaderBook({
    storage,
    accountId: computed(() => owner.value?.accountId ?? null),
  });
  // Written by the read of the books of a reader, which is made after the view that needs it.
  const knownBooks = signal<KnownBooks | null>(null);
  const chosenReaderSession = createChosenReaderSession({
    storage,
    accountId: computed(() => owner.value?.accountId ?? null),
  });
  // Written by the read of one reading session of a reader, which is made after the view that needs it.
  const unknownSession = signal<UnknownSession | null>(null);
  const unsaved = createUnsaved({ signIn, reading, books, waitingSessions: scanning.waitingSessions });
  const unfinished = createUnfinished({
    api,
    reads,
    scheduler,
    reading,
    books,
    navigation,
    maySend: computed(() => owner.value?.maySend === true),
    onNotSignedIn: signIn.expire,
  });
  const deletion = createBookDeletion({
    api,
    accountId: signedInAccountId,
    holdsUnsent: (bookId) =>
      reading.sessions
        .peek()
        .some((session) => session.bookId === bookId && session.summary !== null && session.confirmed !== "summary"),
    onDeleted: (bookId) => {
      const route = navigation.route.peek();
      // The book screen and its questions are of the current book.
      const isShown = (route === "book" || route === "questions") && books.current.peek()?.id === bookId;
      books.drop(bookId);
      // The core server holds them no more, and what the device still holds of them has no book to go to.
      for (const session of reading.sessions.peek()) {
        if (session.bookId === bookId) {
          reading.discard(session.id);
        }
      }
      unfinished.show();
      bookmarks.show();
      // The reading speed comes from reading sessions of any book, so the statistics of others may change.
      void finishedBooks.refresh();
      void balance.refresh();
      // A challenge of a reading speed goes with its book.
      void challenge.refresh();
      // Where it was the last book, the screen has none and leaves by itself.
      if (isShown && !books.empty.peek()) {
        navigation.home();
      }
    },
    onNotSignedIn: signIn.expire,
  });
  const signInForm = createSignInForm(signIn);
  const timeEditor = createTimeEditor(reading.stateTime);
  const justFinished = signal<JustFinished | null>(null);
  const view = createView({
    finishedBooks,
    justFinished,
    signIn,
    reading,
    books,
    navigation,
    scanning,
    bookmarks,
    summaryAsked,
    summarySkippable,
    isOnboarding: onboarding.isOpen,
    chosenReader,
    household,
    chosenReaderBook,
    knownBooks,
    chosenReaderSession,
    unknownSession,
    recordedTime:computed(() => quiz.recorded.value?.readingTime),
  });
  // Asked for only while the books screen or the screen of the submitted reading session shows it:
  // the core server derives it from every reading session.
  const balance = createBalance({
    api,
    storage,
    scheduler,
    reading,
    clock,
    shown: computed(() => {
      const screen = view.screen.value;
      return screen === "books" || screen === "submitted" ? screen : null;
    }),
    submittedStart: computed(() => {
      const session = reading.session.value;
      if (session.kind !== "submitted") {
        return null;
      }
      // The streak that a reading session ends in is that of the day of its last reading interval.
      const held = reading.sessions.value.find(({ id }) => id === session.id);
      return held?.pauses?.at(-1)?.resumedAt ?? session.startedAt;
    }),
    maySend: computed(() => owner.value?.maySend === true),
    signedOut: computed(() => signIn.state.value.kind === "signedOut"),
    onNotSignedIn: signIn.expire,
  });
  // Asked for only while a screen shows something of them: the core server derives them from every reading session.
  const themeShop = createThemeShop({
    api,
    storage,
    scheduler,
    reading,
    shown: computed(() => {
      const screen = view.screen.value;
      return screen === "account" || screen === "onboarding" || screen === "themes" ? screen : null;
    }),
    chosen: computed(() => deviceAccount.value?.theme ?? null),
    editor: settings.theme,
    maySend: sender,
    signedOut: computed(() => signIn.state.value.kind === "signedOut"),
    unanswered: signIn.unanswered,
    onNotSignedIn: signIn.expire,
    onBalance: balance.tell,
  });
  // Asked for only while a screen shows something of it.
  const challenge = createChallenge({
    api,
    storage,
    scheduler,
    reading,
    clock,
    shown: computed(() => {
      const screen = view.screen.value;
      const isShown = screen === "books" || screen === "book" || screen === "challenge" || screen === "submitted";
      return isShown ? screen : null;
    }),
    bookId: computed(() => books.current.value?.id ?? null),
    titleOf: books.titleOf,
    languageOf: books.languageOf,
    maySend: sender,
    signedOut: computed(() => signIn.state.value.kind === "signedOut"),
    onNotSignedIn: signIn.expire,
    onEarned: () => void balance.refresh(),
    onSetAside: () => {
      if (navigation.route.peek() === "challenge") {
        navigation.home();
      }
    },
  });
  const goals = computed(() => deviceAccount.value?.goals ?? []);
  const average = createAverageChoice({ storage, accountId: reading.accountId });
  // What a parent is told of the chosen reader is asked for only while its screen shows.
  const ofReader = {
    scheduler,
    accountId: reading.accountId,
    readerId: computed(() => household.reader.value?.id ?? null),
    maySend: sender,
    unanswered: signIn.unanswered,
    clock,
    onNotSignedIn: signIn.expire,
  };
  const readerOverview = createReaderOverview({
    ...ofReader,
    api,
    covers: ports.covers,
    shown: computed(() => view.screen.value === "householdReader"),
  });
  const readerGraphs = createReaderGraphs({
    ...ofReader,
    api,
    average,
    name: computed(() => household.reader.value?.name ?? null),
    shown: computed(() => view.screen.value === "readerGraphs"),
  });
  const readerName = computed(() => household.reader.value?.name ?? null);
  const readerDays = createReaderDays({
    ...ofReader,
    api,
    shown: computed(() => view.screen.value === "householdReader"),
    overviewNotice: readerOverview.notice,
  });
  // The chosen book counts only where it is of the chosen reader.
  const chosenBookId = computed(() => {
    const held = chosenReaderBook.held.value;
    return held?.readerId === ofReader.readerId.value ? held.bookId : null;
  });
  const readerBooks = createReaderBooks({
    ...ofReader,
    api,
    covers: ports.covers,
    name: readerName,
    chosenBookId,
    shown: computed(() => view.screen.value === "readerBooks" || view.screen.value === "readerBook"),
    onChosen: (readerId, bookId) => {
      chosenReaderBook.choose(readerId, bookId);
      navigation.open("readerBook");
    },
    onKnown: (known) => {
      knownBooks.value = known;
    },
  });
  const readerBookSessions = createReaderBookSessions({
    ...ofReader,
    api,
    bookId: chosenBookId,
    booksNotice: readerBooks.notice,
    shown: computed(() => view.screen.value === "readerBook"),
  });
  const readerSession = createReaderSession({
    ...ofReader,
    api,
    covers: ports.covers,
    chosen: chosenReaderSession,
    unknownSession,
    shown: computed(() => view.screen.value === "readerSession" || view.screen.value === "readerBookSession"),
    open: (route) => {
      navigation.open(route);
    },
  });
  // Asked for only while the statistics screen shows, and the celebration with a goal that has averages.
  const statisticsOverTime = createStatisticsOverTime({
    api,
    behind,
    average,
    scheduler,
    reading,
    clock,
    shown: computed(() => {
      const screen = view.screen.value;
      return screen === "statistics" || (screen === "celebration" && hasAverages(goals.value));
    }),
    titleOf: books.titleOf,
    goals,
    maySend: computed(() => owner.value?.maySend === true),
    unanswered: signIn.unanswered,
    onNotSignedIn: signIn.expire,
  });
  const wordNaming = createWordNaming({
    api,
    scheduler,
    reading,
    scanning,
    screen: view.screen,
    languageOf: books.languageOf,
    maySend: sender,
    onNotSignedIn: signIn.expire,
  });
  // Asked for only while the collection shows.
  const collection = createCollection({
    api,
    scheduler,
    accountId: reading.accountId,
    goals: computed(() => deviceAccount.value?.goals ?? []),
    shown: computed(() => view.screen.value === "collection"),
    maySend: sender,
    unanswered: signIn.unanswered,
    titleOf: books.titleOf,
    locale,
    onNotSignedIn: signIn.expire,
  });
  // Asked for only while a screen shows the book and offers to finish it.
  const bookProgress = createBookProgress({
    api,
    scheduler,
    reading,
    bookId: computed(() => {
      const screen = view.screen.value;
      if (screen === "submitted") {
        return view.bookId.value;
      }
      return screen === "book" ? (books.current.value?.id ?? null) : null;
    }),
    waitingSessions: scanning.waitingSessions,
    maySend: computed(() => owner.value?.maySend === true),
    behind,
    onNotSignedIn: signIn.expire,
  });
  const celebration = createCelebration({
    view,
    reading,
    books,
    finishedBooks,
    justFinished,
    statisticsOverTime,
    behind,
    goals,
    unanswered: signIn.unanswered,
    navigation,
  });
  const progress = createProgress({
    known: bookProgress.known,
    justFinished,
    open: celebration.open,
    recorded: quiz.recorded,
    pageCount: computed(() => books.pageCountOf(bookIdOf(reading.session.value))),
    pagesRead: bookProgress.pages,
    pageCountOf: books.pageCountOf,
    finishBook: reading.finishBook,
  });
  // What a form says belongs to the visit of its screen, and the sign-in form
  // holds a password. What a person typed stays for the way back.
  view.screen.subscribe((screen) => {
    // Each screen of a stopped reading session shows the count of the core server, also after a reload.
    if (screen === "scan" || screen === "nameWords" || screen === "summary" || screen === "submitted") {
      scanning.recount();
    }
    if (screen !== "checkBook") {
      books.form.clearMessages();
    }
    if (screen !== "submitted" && screen !== "book") {
      timeEditor.close();
    }
    if (screen !== "books") {
      books.clearAdded();
      reading.clearEnded();
      unsaved.cancel();
    }
    if (screen === "books" || screen === "book") {
      unfinished.show();
    }
    if (screen === "books" || screen === "book" || screen === "questions") {
      bookmarks.show();
    } else {
      bookmarks.hide();
    }
    if (screen !== "book") {
      unfinished.cancel();
      deletion.clear();
    }
    if (screen !== "findBook") {
      books.search.clearMessages();
    }
    if (screen !== "book" && screen !== "submitted" && screen !== "questions" && screen !== "celebration") {
      progress.clear();
    }
    if (screen !== "signIn") {
      signInForm.clear();
    }
    if (screen !== "readerSettings") {
      household.leaveSettings();
    }
  });
  // The screen before it stands in for a book where the household has none, for the questions of a book
  // without a bookmark and for the celebration of a book that is not finished. Once that is known, the
  // history follows. The value names the route to leave, so the history, which moves later than it is
  // asked to, is asked once.
  // A path of the household that shows another screen is left only once the core server confirmed the sign-in: the
  // parent who signs in lands on the screen that they opened.
  function leavesHousehold(route: Route, screen: Screen): boolean {
    const accountId = signedInAccountId.value;
    if (accountId === null || !householdRoutes.includes(route)) {
      return false;
    }
    if (screen === "books") {
      return true;
    }
    // A choice that was not read for this account yet says nothing.
    return screen === "household" && route !== "household" && chosenReader.held.value?.accountId === accountId;
  }
  const vacant = computed(() => {
    const route = navigation.route.value;
    const screen = view.screen.value;
    if (leavesHousehold(route, screen)) {
      return route;
    }
    if (screen === "books" && books.empty.value) {
      return route === "book" || route === "questions" || route === "celebration" ? route : null;
    }
    if (route === "celebration") {
      const isBefore = screen === "book" || screen === "books" || screen === "submitted";
      return isBefore && finishedBooks.settled.value ? route : null;
    }
    return route === "questions" && screen === "book" && bookmarks.settled.value ? route : null;
  });
  vacant.subscribe((route) => {
    if (route === null) {
      return;
    }
    // A path of the household without its reader or its book leads to the household screen in one move, past the
    // screens between, which show the household screen too or have something to show.
    if (householdRoutes.includes(route) && view.screen.peek() === "household") {
      navigation.backTo("household");
    } else {
      navigation.back();
    }
  });
  // The screens of the household can open before the sign-in is confirmed, and ask for the accounts once it is. They
  // count as one, so a move between them asks nothing and replaces no editor.
  const showsHousehold = computed(
    () => householdRoutes.includes(view.screen.value) && signedInAccountId.value !== null,
  );
  showsHousehold.subscribe((shows) => {
    if (shows) {
      void household.load();
    }
  });

  async function wake(): Promise<void> {
    await signIn.check();
    scanning.wake();
    spines.wake();
    // Without the accounts a parent has no reader. A sign-in that the check just confirmed asks for them already.
    const accounts = showsHousehold.peek() ? household.wake() : Promise.resolve();
    await Promise.all([accounts, readerOverview.wake(), readerGraphs.wake(), readerDays.wake(), readerBooks.wake(), readerBookSessions.wake(), readerSession.wake(), reading.wake(),books.wake(), quiz.wake(), unfinished.wake(), bookmarks.wake(), bookProgress.wake(), finishedBooks.wake(), balance.wake(), themeShop.wake(), statisticsOverTime.wake(), wordNaming.wake(), collection.wake(), challenge.wake()]);
  }

  return {
    signIn,
    signInForm,
    appLanguage,
    signOut: createSignOut(signIn, navigation),
    reading,
    books,
    bookLanguages: settings.bookLanguages,
    appLanguageEditor: settings.appLanguage,
    settings,
    onboarding,
    theme: computed(() => {
      const chosen = deviceAccount.value?.theme;
      return isTheme(chosen) ? chosen : null;
    }),
    household,
    readerOverview,
    readerGraphs,
    readerDays,
    readerBooks,
    readerBookSessions,
    readerSession,
    quiz,
    timeEditor,
    scanning,
    pageNote: createPageNote({
      scanning,
      startNote: bookmarks.startNote,
      pageCount: computed(() => books.pageCountOf(bookIdOf(reading.session.value))),
    }),
    readingCamera: createReadingCamera({ reading, scanning }),
    progress,
    deletion,
    unsaved,
    unfinished,
    bookmarks,
    bookProgress,
    finishedBooks,
    celebration,
    spines,
    balance,
    themeShop,
    challenge,
    statisticsOverTime,
    wordNaming,
    collection,
    faults:createFaultNotices(ports.reload),
    view,
    navigation,
    wake,
    storageChanged: async (key) => {
      const shown = owner.peek();
      if (key === null || key === ACCOUNT_KEY) {
        // Another tab signed an account in or out, or this page missed what
        // other tabs stored: the browser may hold another sign-in.
        const checked = signIn.reload();
        reading.reload();
        await checked;
      } else if (shown !== null && (key === recordKey(shown.accountId) || key === version1Key(shown.accountId))) {
        reading.reload();
      } else {
        return;
      }
      await reading.flush();
    },
  };
}
