import { computed, signal, type ReadonlySignal } from "@preact/signals";

import { locale, type MessageKey } from "../messages";
import type { Books } from "./books";
import { formatElapsed, readingTimeInWords } from "./format";
import type { Navigation, Route } from "./navigation";
import type { Reading } from "./reading";
import type { Scanning } from "./scanning";
import { bookIdOf, draftOf, screenFor, summaryIsSaved, summaryOf, type Screen } from "./screen";
import type { SignIn, SignInState } from "./sign-in";

/** What the screens show of the sign-in and of the reading session on the device. */
export interface View {
  readonly screen: ReadonlySignal<Screen>;
  /** Whether the account that is signed in belongs to a parent. A parent has the household screen. */
  readonly isParent: ReadonlySignal<boolean>;
  /** What to say while the core server has not said who is signed in. */
  readonly checkingNotice: ReadonlySignal<MessageKey>;
  /** The title of the book of the reading session. Empty while the app does not know it. */
  readonly bookTitle: ReadonlySignal<string>;
  /** Where the browser finds the cover of the book of the reading session, or null when the book has none. */
  readonly bookCover: ReadonlySignal<string | null>;
  /** The book of the reading session, or null. */
  readonly bookId: ReadonlySignal<string | null>;
  /** The elapsed reading time, as a reader reads it. */
  readonly elapsed: ReadonlySignal<string>;
  /**
   * How long the reader read, in words rounded down to whole minutes, with the number of pages where the device read
   * any: a message and its values.
   */
  readonly readFor: ReadonlySignal<{ readonly message: MessageKey; readonly values: Readonly<Record<string, string>> }>;
  /** The hint under the question of the summary. The one place that chooses it, for a hint per age range later. */
  readonly summaryHint: ReadonlySignal<MessageKey>;
  readonly draft: ReadonlySignal<string>;
  readonly summary: ReadonlySignal<string>;
  /** Whether the device holds a submitted summary that the core server has not rejected. */
  readonly summarySaved: ReadonlySignal<boolean>;
  /** That writes stay on the device for now, or null. */
  readonly unsentNotice: ReadonlySignal<MessageKey | null>;
  /** Whether something waits on the device that another attempt can deliver, so the reader can send it now. */
  readonly offersSendNow: ReadonlySignal<boolean>;
  /**
   * That pages are not read yet, or null. The screens of the pages and of the submitted reading session show each
   * such photo themselves, and a waiting write is told by `unsentNotice`.
   */
  readonly unreadNotice: ReadonlySignal<MessageKey | null>;
  /** Leave the screen of the submitted reading session, for the books. */
  readonly showBooks: () => void;
}

export interface ViewPorts {
  readonly signIn: Pick<SignIn, "state" | "unanswered">;
  readonly reading: Pick<Reading, "session" | "elapsedMilliseconds" | "waitingWrites" | "rejections" | "leaveSubmitted">;
  readonly books: Pick<Books, "titleOf" | "coverOf">;
  readonly navigation: Pick<Navigation, "route" | "home">;
  readonly scanning: Pick<Scanning, "pages" | "sending" | "waiting" | "unread">;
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

function isParent(state: SignInState): boolean {
  switch (state.kind) {
    case "signedIn":
      return state.account.role === "parent";
    case "unknown":
      return state.lastAccount?.role === "parent";
    case "signedOut":
      return false;
  }
}

export function createView({ signIn, reading, books, navigation, scanning }: ViewPorts): View {
  const { session } = reading;
  // The account whose sign-in the core server confirmed last in this page.
  const confirmedAccountId = signal<string | null>(null);
  signIn.state.subscribe((state) => {
    if (state.kind === "signedIn") {
      confirmedAccountId.value = state.account.id;
    } else if (state.kind === "signedOut") {
      confirmedAccountId.value = null;
    }
  });

  // Only a parent sees the household. A reader who opens its path lands on the account.
  const route = computed<Route>(() =>
    navigation.route.value === "household" && !isParent(signIn.state.value) ? "account" : navigation.route.value,
  );

  const screen = computed(() => screenFor(signIn.state.value, session.value, confirmedAccountId.value, route.value));

  return {
    isParent: computed(() => isParent(signIn.state.value)),
    screen,
    unreadNotice: computed(() => {
      const told = screen.value === "scan" || screen.value === "submitted" || reading.waitingWrites.value.length > 0;
      return scanning.unread.value && !told ? "pagesUnreadNotice" : null;
    }),
    checkingNotice: computed(() => (signIn.unanswered.value ? "serverUnreachable" : "serverChecking")),
    bookTitle: computed(() => books.titleOf(bookIdOf(session.value)) ?? ""),
    bookCover: computed(() => books.coverOf(bookIdOf(session.value))),
    bookId: computed(() => bookIdOf(session.value)),
    elapsed: computed(() => formatElapsed(reading.elapsedMilliseconds.value)),
    readFor: computed(() => {
      const time = readingTimeInWords(reading.elapsedMilliseconds.value, locale.value);
      return readForOf(scanning.sending.value ? null : scanning.pages.value, time);
    }),
    summaryHint: computed(() => "summaryHint"),
    draft: computed(() => draftOf(session.value)),
    summary: computed(() => summaryOf(session.value)),
    summarySaved: computed(() => summaryIsSaved(session.value, reading.rejections.value)),
    unsentNotice: computed(() => (reading.waitingWrites.value.length > 0 ? "unsentNotice" : null)),
    offersSendNow: computed(() => reading.waitingWrites.value.length > 0 || scanning.waiting.value),
    showBooks: () => {
      reading.leaveSubmitted();
      // The reader leaves a screen of the history too, wherever it stands.
      navigation.home();
    },
  };
}
