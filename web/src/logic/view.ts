import { computed, signal, type ReadonlySignal } from "@preact/signals";

import { locale, type MessageKey } from "../messages";
import type { Bookmarks } from "./bookmarks";
import type { Books } from "./books";
import type { ChosenReader } from "./chosen-reader";
import type { ChosenReaderBook } from "./chosen-reader-book";
import type { ChosenReaderSession } from "./chosen-reader-session";
import type { KnownBooks } from "./reader-books";
import type { FinishedBooks } from "./finished-books";
import type { Household } from "./household";
import type { JustFinished } from "./progress";
import { formatElapsed, MINUTE, momentInWords, readingTimeInWords } from "./format";
import type { Account, RecordedReadingTime } from "./ports";
import { timeShown, type TimeShown } from "./reading-time";
import type { Navigation, Route } from "./navigation";
import { submittedShown } from "./quiz";
import type { Reading } from "./reading";
import type { Scanning } from "./scanning";
import { bookIdOf, draftOf, screenFor, summaryIsSaved, summaryOf, type Screen } from "./screen";
import type { SignIn, SignInState } from "./sign-in";
import { canHandIn, roomFor, type SummaryRoom } from "./summary-room";

/** The screens of the household, which only a parent sees. */
export const householdRoutes: readonly Screen[] = [
  "household",
  "householdReader",
  "readerSettings",
  "readerGraphs",
  "readerBooks",
  "readerBook",
  "readerSession",
  "readerBookSession",
];

/** The screens of the household that are of the chosen book. */
const OF_BOOK: readonly Route[] = ["readerBook", "readerBookSession"];
/** The screens of the household that are of the chosen reading session. */
const OF_SESSION: readonly Route[] = ["readerSession", "readerBookSession"];

/** A reading session of a reader that the core server answered as unknown. */
export interface UnknownSession {
  readonly readerId: string;
  readonly readingSessionId: string;
}

/** What the screens show of the sign-in and of the reading session on the device. */
export interface View {
  readonly screen: ReadonlySignal<Screen>;
  /** Whether the account that is signed in belongs to a parent. A parent has the household screen. */
  readonly isParent: ReadonlySignal<boolean>;
  /** For how many days the core server keeps the photos of pages of the account, or null where it keeps none. */
  readonly photosKeptDays: ReadonlySignal<number | null>;
  /** What to say while the core server has not said who is signed in. */
  readonly checkingNotice: ReadonlySignal<MessageKey>;
  /** The title of the book of the reading session. Empty while the app does not know it. */
  readonly bookTitle: ReadonlySignal<string>;
  /** Where the browser finds the cover of the book of the reading session, or null when the book has none. */
  readonly bookCover: ReadonlySignal<string | null>;
  /** The book of the reading session, or null. */
  readonly bookId: ReadonlySignal<string | null>;
  /** The book whose celebration the screens lead to: that of the submitted reading session, else the current one. */
  readonly celebrated: ReadonlySignal<string | null>;
  /** The elapsed reading time, as a reader reads it. */
  readonly elapsed: ReadonlySignal<string>;
  /**
   * How long the reader read, in words rounded down to whole minutes, with the number of pages where the device read
   * any: a message and its values.
   */
  readonly readFor: ReadonlySignal<{ readonly message: MessageKey; readonly values: Readonly<Record<string, string>> }>;
  /** The reading time of the submitted reading session that can be changed, or null. */
  readonly time: ReadonlySignal<TimeShown | null>;
  /** The hint under the question of the summary. The one place that chooses it, for a hint per age range later. */
  readonly summaryHint: ReadonlySignal<MessageKey>;
  readonly draft: ReadonlySignal<string>;
  /** Whether the screen before the hand-in has the field of the summary: one is asked, or there is text to show. */
  readonly summaryField: ReadonlySignal<boolean>;
  /** Whether the reader can hand in without writing. */
  readonly summaryOptional: ReadonlySignal<boolean>;
  /** Whether the draft can be handed in: within the limit, and not blank unless a summary is optional. */
  readonly canHandIn: ReadonlySignal<boolean>;
  /** Whether the summary screen offers to skip the summary (SCREEN-106). */
  readonly summarySkippable: ReadonlySignal<boolean>;
  /** Whether the summary screen is that of a handed-in reading session whose summary was skipped. */
  readonly writingSummary: ReadonlySignal<boolean>;
  /** When that reading session stopped, as a person reads it, or null on every other screen. */
  readonly summaryMoment: ReadonlySignal<string | null>;
  /** Whether the reader of the submitted reading session can still write its skipped summary (SCREEN-107). */
  readonly canWriteSummary: ReadonlySignal<boolean>;
  /** What the screen of the submitted reading session says about that, or null. */
  readonly summaryStillOpen: ReadonlySignal<MessageKey | null>;
  /** The reading session of the current book whose skipped summary the book screen offers, or null. */
  readonly skippedOfBook: ReadonlySignal<string | null>;
  /** What the book screen says beside that offer, or null. */
  readonly bookSummaryHint: ReadonlySignal<MessageKey | null>;
  /** Open the summary screen of a reading session with a skipped summary. */
  readonly writeSummary: (readingSessionId: string) => void;
  /** Go back from it to the screen that it was opened from. It sends nothing, and the typed text stays. */
  readonly leaveSummary: () => void;
  /** Skip the summary, or on the reopened screen leave it. */
  readonly skipSummary: () => void;
  /** How many characters the summary still has, or has too many: a message and its value. Null far from the limit. */
  readonly summaryRoom: ReadonlySignal<{ readonly message: MessageKey; readonly values: { readonly count: string } } | null>;
  /** That the draft nears or passes the limit, or null. It changes at those two points and not at each key. */
  readonly summaryRoomNotice: ReadonlySignal<MessageKey | null>;
  readonly summary: ReadonlySignal<string>;
  /** Whether the device holds a submitted summary whose reading session the core server has not refused. */
  readonly summarySaved: ReadonlySignal<boolean>;
  /** The same for a reading session that was handed in without a summary. */
  readonly readingSaved: ReadonlySignal<boolean>;
  /** That writes stay on the device after a failed attempt, and why, or null. */
  readonly unsentNotice: ReadonlySignal<MessageKey | null>;
  /** What the books screen says of its books: why it has none, or that they come from the device in an outage, or null. */
  readonly booksNotice: ReadonlySignal<MessageKey | null>;
  /**
   * Whether something waits on the device that another attempt can deliver, so the reader can send it now. A photo
   * or a removal is not offered on the reading screen (SCREEN-025).
   */
  readonly offersSendNow: ReadonlySignal<boolean>;
  /**
   * That pages are not read yet, or null. The screens of the pages and of the submitted reading session show each
   * such photo themselves, and a waiting write is told by `unsentNotice`.
   */
  readonly unreadNotice: ReadonlySignal<MessageKey | null>;
  /** Leave the screen of the submitted reading session, for the books. */
  readonly showBooks: () => void;
  /** Open the questions over the screen of the submitted reading session. */
  readonly showQuestions: () => void;
  /** Leave the photos or the summary for the books, and finish the reading session later. */
  readonly finishLater: () => void;
}

export interface ViewPorts {
  readonly signIn: Pick<SignIn, "state" | "unanswered">;
  readonly reading: Pick<
    Reading,
    | "session"
    | "sessions"
    | "elapsedMilliseconds"
    | "waitingWrites"
    | "waitingCauses"
    | "leaveSubmitted"
    | "setAside"
    | "statedTimes"
    | "skipSummary"
    | "openSkipped"
    | "answeredElsewhere"
    | "leftSkipped"
  >;
  /** The reading time that the core server counts for the submitted reading session, once it has told one. */
  readonly recordedTime: ReadonlySignal<RecordedReadingTime | undefined>;
  readonly books: Pick<Books, "titleOf" | "coverOf" | "current" | "notice" | "fromDevice">;
  readonly navigation: Pick<Navigation, "route" | "home" | "open">;
  readonly scanning: Pick<Scanning, "pages" | "sending" | "waiting" | "unread">;
  readonly bookmarks: Pick<Bookmarks, "has" | "readingSessionId">;
  readonly finishedBooks: Pick<FinishedBooks, "isFinished">;
  readonly justFinished: ReadonlySignal<JustFinished | null>;
  /** Whether the shown reading session asks a summary to hand in. */
  readonly summaryAsked: ReadonlySignal<boolean>;
  /** Whether the reader of the shown reading session can skip the summary. */
  readonly summarySkippable: ReadonlySignal<boolean>;
  /** Whether the onboarding stands in place of the chosen screen. */
  readonly isOnboarding: ReadonlySignal<boolean>;
  readonly chosenReader: Pick<ChosenReader, "held">;
  readonly household: Pick<Household, "members">;
  readonly chosenReaderBook: Pick<ChosenReaderBook, "held">;
  /** The books that the core server told last of a reader, or null. */
  readonly knownBooks: ReadonlySignal<KnownBooks | null>;
  readonly chosenReaderSession: Pick<ChosenReaderSession, "held">;
  /** The chosen reading session that the core server answered as unknown, or null. */
  readonly unknownSession: ReadonlySignal<UnknownSession | null>;
}

// The sentence by the number of pages: none read on the device, one, or more.
const READ_FOR = {
  none: { timed: "readFor", underMinute: "readForUnderMinute" },
  one: { timed: "readPageFor", underMinute: "readPageForUnderMinute" },
  many: { timed: "readPagesFor", underMinute: "readPagesForUnderMinute" },
} as const;

// The number is null while a photo is read, and an ellipsis stands in its place.
function readForOf(pages: number | null, time: string | null) {
  const sentences = READ_FOR[pages === 0 ? "none" : pages === 1 ? "one" : "many"];
  const count: Record<string, string> = pages === 0 || pages === 1 ? {} : { pages: String(pages ?? "…") };
  return time === null
    ? { message: sentences.underMinute, values: count }
    : { message: sentences.timed, values: { ...count, time } };
}

const ROOM = {
  left: { one: "summaryCharacterLeft", many: "summaryCharactersLeft", notice: "summaryNearLimit" },
  tooMany: { one: "summaryCharacterTooMany", many: "summaryCharactersTooMany", notice: "rejectionSummaryTooLong" },
} as const satisfies Readonly<Record<SummaryRoom["kind"], Readonly<Record<"one" | "many" | "notice", MessageKey>>>>;

/** The account that is signed in, or the last one while the core server gives no answer. */
function accountShown(state: SignInState): Account | null {
  switch (state.kind) {
    case "signedIn":
      return state.account;
    case "unknown":
      return state.lastAccount;
    case "signedOut":
      return null;
  }
}

function isParent(state: SignInState): boolean {
  return accountShown(state)?.role === "parent";
}

export function createView(ports: ViewPorts): View {
  const { signIn, reading, books, navigation, scanning, bookmarks, summaryAsked } = ports;
  const { session } = reading;

  /** The questions of the current book need its bookmark, unless they are of a submitted reading session. */
  function hasQuestionsRoute(): boolean {
    return bookmarks.has.value || submittedShown(session.value) !== null;
  }

  /** The celebration is of the book of the submitted reading session, else of the current one. */
  const celebrated = computed(() =>
    submittedShown(session.value) === null ? (books.current.value?.id ?? null) : bookIdOf(session.value),
  );
  /** It needs the book to be finished, or to have been finished just now. */
  function hasCelebrationRoute(): boolean {
    const bookId = celebrated.value;
    return bookId !== null && (ports.finishedBooks.isFinished(bookId) || ports.justFinished.value?.bookId === bookId);
  }

  /**
   * Whether the screens of a reader can show for this account. While the choice or the list is not known, the chosen
   * screen stays.
   */
  function mayShowReader(accountId: string): boolean {
    const held = ports.chosenReader.held.value;
    if (held?.accountId !== accountId) {
      return true;
    }
    const members = ports.household.members.value;
    return (
      held.readerId !== null &&
      (members.length === 0 || members.some(({ id, role }) => id === held.readerId && role === "reader"))
    );
  }

  /**
   * Whether the screen of one book can show: a book of the chosen reader is chosen, and the books of that reader, once
   * known, hold it. While a choice was not read for this account yet, the chosen screen stays.
   */
  function mayShowBook(accountId: string): boolean {
    const reader = ports.chosenReader.held.value;
    const held = ports.chosenReaderBook.held.value;
    if (reader?.accountId !== accountId || held?.accountId !== accountId) {
      return true;
    }
    const { readerId, bookId } = held;
    if (bookId === null || readerId !== reader.readerId) {
      return false;
    }
    const known = ports.knownBooks.value;
    return known?.readerId !== readerId || known.bookIds.includes(bookId);
  }

  /** Whether the core server answered this reading session of this reader as unknown. */
  function isUnknownSession(readerId: string | null, readingSessionId: string): boolean {
    const unknown = ports.unknownSession.value;
    return unknown?.readerId === readerId && unknown.readingSessionId === readingSessionId;
  }

  /**
   * Whether the screen of one reading session can show: one of the chosen reader is chosen, and the core server has not
   * answered it as unknown. While a choice was not read for this account yet, the chosen screen stays.
   */
  function mayShowSession(accountId: string): boolean {
    const reader = ports.chosenReader.held.value;
    const held = ports.chosenReaderSession.held.value;
    if (reader?.accountId !== accountId || held?.accountId !== accountId) {
      return true;
    }
    const { readerId, readingSessionId } = held;
    const isOfReader = readingSessionId !== null && readerId === reader.readerId;
    return isOfReader && !isUnknownSession(readerId, readingSessionId);
  }

  /** The screen of the household that the path leads a parent to. */
  function householdRoute(chosen: Route, accountId: string): Route {
    if (chosen === "household") {
      return chosen;
    }
    const hasBook = !OF_BOOK.includes(chosen) || mayShowBook(accountId);
    const hasSession = !OF_SESSION.includes(chosen) || mayShowSession(accountId);
    return mayShowReader(accountId) && hasBook && hasSession ? chosen : "household";
  }

  const route = computed<Route>(() => {
    const chosen = navigation.route.value;
    // Only a parent sees the household. A reader who opens one of its paths lands on the books.
    if (householdRoutes.includes(chosen)) {
      const account = accountShown(signIn.state.value);
      return account?.role === "parent" ? householdRoute(chosen, account.id) : "books";
    }
    // A path with nothing to show on it shows the screen before it.
    const isEmpty =
      (chosen === "questions" && !hasQuestionsRoute()) || (chosen === "celebration" && !hasCelebrationRoute());
    const ofBook = isEmpty ? "book" : chosen;
    return ofBook === "book" && books.current.value === null ? "books" : ofBook;
  });

  const beneath = computed(() =>
    screenFor(signIn.state.value, session.value, route.value, ports.isOnboarding.value),
  );
  /** Whether the reader of the shown reading session can still write its skipped summary. */
  const canWriteSummary = computed(() => session.value.kind === "submitted" && session.value.draft !== undefined);
  // The reading session whose skipped summary the reader writes. It opens over the screen of the submitted reading
  // session or over its book screen, and has no path of its own: a reload lands beneath.
  const writing = signal<string | null>(null);
  const screen = computed<Screen>(() => {
    const under = beneath.value;
    const shown = session.value;
    const isWriting = shown.kind === "submitted" && shown.id === writing.value && canWriteSummary.value;
    return isWriting && (under === "submitted" || under === "book") ? "summary" : under;
  });
  function leaveSummary(): void {
    const id = writing.peek();
    if (id !== null) {
      writing.value = null;
      reading.leftSkipped(id);
    }
  }
  // Another screen beneath, as after the browser's own Back, leaves the summary.
  beneath.subscribe(leaveSummary);
  const skippedOfBook = computed(() => {
    const bookId = books.current.value?.id;
    const marked = reading.sessions.value.filter((held) => held.skipped === true && held.bookId === bookId);
    const [last] = marked.toSorted((one, other) => Date.parse(other.startedAt ?? "") - Date.parse(one.startedAt ?? ""));
    return last?.id ?? null;
  });
  /** An answer from elsewhere makes the hint untrue: the way back only keeps the typed text then. */
  const hintOf = (id: string): MessageKey | null =>
    reading.answeredElsewhere.value.has(id) ? null : "summaryStillOpen";
  const draft = computed(() => draftOf(session.value));
  const room = computed(() => roomFor(draft.value));

  // Whether the screen before the hand-in opened with the field, so the field stays while a reader clears it.
  const handingIn = computed(() => {
    const shown = session.value;
    return screen.value === "summary" && shown.kind === "awaitingSummary" ? shown.id : null;
  });
  const openedWithField = signal(false);
  handingIn.subscribe(() => {
    openedWithField.value = summaryAsked.peek() || draft.peek().trim() !== "";
  });

  // An unreachable core server is told before one that cannot save: it is the first thing to come back.
  const unsentNotice = computed<MessageKey | null>(() => {
    if (reading.waitingWrites.value.length === 0) {
      return null;
    }
    const causes = [...reading.waitingCauses.value.values()];
    if (signIn.unanswered.value || causes.includes("unreachable")) {
      return "unsentUnreachable";
    }
    return causes.includes("failed") ? "unsentFailed" : null;
  });

  const time = computed(() => {
    const shown = session.value;
    return shown.kind === "submitted"
      ? timeShown(shown, ports.recordedTime.value, reading.statedTimes.value, locale.value)
      : null;
  });

  return {
    time,
    isParent: computed(() => isParent(signIn.state.value)),
    photosKeptDays: computed(() => accountShown(signIn.state.value)?.photosKeptDays ?? null),
    screen,
    unreadNotice: computed(() => {
      // A photo calls nobody back from the book, and the screens of the photos show each one themselves.
      const isLeftAlone = screen.value === "reading" || screen.value === "scan" || screen.value === "submitted";
      const told = isLeftAlone || reading.waitingWrites.value.length > 0;
      return scanning.unread.value && !told ? "pagesUnreadNotice" : null;
    }),
    checkingNotice: computed(() => (signIn.unanswered.value ? "serverUnreachable" : "serverChecking")),
    bookTitle: computed(() => books.titleOf(bookIdOf(session.value)) ?? ""),
    bookCover: computed(() => books.coverOf(bookIdOf(session.value))),
    bookId: computed(() => bookIdOf(session.value)),
    celebrated,
    elapsed: computed(() => formatElapsed(reading.elapsedMilliseconds.value)),
    readFor: computed(() => {
      const counted = time.value === null ? reading.elapsedMilliseconds.value : time.value.minutes * MINUTE;
      const words = readingTimeInWords(counted, locale.value);
      return readForOf(scanning.sending.value ? null : scanning.pages.value, words);
    }),
    summaryHint: computed(() => "summaryHint"),
    draft,
    // Text that comes while the screen is open is shown too: the device never hides what it holds.
    summaryField: computed(() => summaryAsked.value || openedWithField.value || draft.value.trim() !== ""),
    summaryOptional: computed(() => !summaryAsked.value),
    canHandIn: computed(() => canHandIn(draft.value, !summaryAsked.value)),
    summaryRoom: computed(() => {
      if (room.value === null) {
        return null;
      }
      const { kind, count } = room.value;
      return { message: ROOM[kind][count === 1 ? "one" : "many"], values: { count: String(count) } };
    }),
    // A handed-in reading session shows its field only on the summary screen.
    summaryRoomNotice: computed(() => {
      const isHidden = session.value.kind === "submitted" && screen.value !== "summary";
      return room.value === null || isHidden ? null : ROOM[room.value.kind].notice;
    }),
    summarySkippable: ports.summarySkippable,
    writingSummary: computed(() => screen.value === "summary" && session.value.kind === "submitted"),
    summaryMoment: computed(() => {
      const shown = session.value;
      return screen.value === "summary" && shown.kind === "submitted"
        ? momentInWords(shown.stoppedAt, locale.value)
        : null;
    }),
    canWriteSummary,
    summaryStillOpen: computed(() => {
      const shown = session.value;
      return shown.kind === "submitted" && canWriteSummary.value ? hintOf(shown.id) : null;
    }),
    skippedOfBook,
    bookSummaryHint: computed(() => {
      const id = skippedOfBook.value;
      // The questions on the book screen are those of the bookmark. Answering those of another one ends nothing here.
      const beside = bookmarks.readingSessionId.value;
      return id === null || (beside !== null && beside !== id) ? null : hintOf(id);
    }),
    writeSummary: (id) => {
      reading.openSkipped(id);
      writing.value = id;
    },
    leaveSummary,
    skipSummary: () => {
      if (writing.peek() === null) {
        reading.skipSummary();
      } else {
        leaveSummary();
      }
    },
    summary: computed(() => summaryOf(session.value)),
    summarySaved: computed(
      () => summaryOf(session.value) !== "" && summaryIsSaved(session.value, reading.sessions.value),
    ),
    readingSaved: computed(
      () => summaryOf(session.value) === "" && summaryIsSaved(session.value, reading.sessions.value),
    ),
    unsentNotice,
    booksNotice: computed(() => {
      // The notice of the unsent writes says already that the core server is out of reach.
      const tellsOutage = books.fromDevice.value && unsentNotice.value === null;
      return books.notice.value ?? (tellsOutage ? "booksOffline" : null);
    }),
    offersSendNow: computed(
      () => reading.waitingWrites.value.length > 0 || (screen.value !== "reading" && scanning.waiting.value),
    ),
    showBooks: () => {
      reading.leaveSubmitted();
      // The reader leaves a screen of the history too, wherever it stands.
      navigation.home();
    },
    showQuestions: () => {
      navigation.open("questions");
    },
    finishLater: () => {
      reading.setAside();
      navigation.home();
    },
  };
}
