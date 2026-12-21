import { computed, signal, type ReadonlySignal } from "@preact/signals";

import { locale, type MessageKey } from "../messages";
import type { Books } from "./books";
import { formatElapsed, readingTimeInWords } from "./format";
import type { Navigation } from "./navigation";
import type { Reading } from "./reading";
import { bookIdOf, draftOf, screenFor, summaryIsSaved, summaryOf, type Screen } from "./screen";
import type { SignIn } from "./sign-in";

/** What the screens show of the sign-in and of the reading session on the device. */
export interface View {
  readonly screen: ReadonlySignal<Screen>;
  /** What to say while the core server has not said who is signed in. */
  readonly checkingNotice: ReadonlySignal<MessageKey>;
  /** The title of the book of the reading session. Empty while the app does not know it. */
  readonly bookTitle: ReadonlySignal<string>;
  /** Where the browser finds the cover of the book of the reading session, or null when the book has none. */
  readonly bookCover: ReadonlySignal<string | null>;
  /** The elapsed reading time, as a reader reads it. */
  readonly elapsed: ReadonlySignal<string>;
  /** How long the reader read, as a message and its values: in words, rounded down to whole minutes. */
  readonly readFor: ReadonlySignal<{ readonly message: MessageKey; readonly values: Readonly<Record<string, string>> }>;
  /** The hint under the question of the summary. The one place that chooses it, for a hint per age range later. */
  readonly summaryHint: ReadonlySignal<MessageKey>;
  readonly draft: ReadonlySignal<string>;
  readonly summary: ReadonlySignal<string>;
  /** Whether the device holds a submitted summary that the core server has not rejected. */
  readonly summarySaved: ReadonlySignal<boolean>;
  /** That writes stay on the device for now, or null. */
  readonly unsentNotice: ReadonlySignal<MessageKey | null>;
  /** Leave the screen of the submitted reading session, for the books. */
  readonly showBooks: () => void;
}

export interface ViewPorts {
  readonly signIn: Pick<SignIn, "state" | "unanswered">;
  readonly reading: Pick<Reading, "session" | "elapsedMilliseconds" | "waitingWrites" | "rejections">;
  readonly books: Pick<Books, "titleOf" | "coverOf">;
  readonly navigation: Pick<Navigation, "route" | "home">;
}

export function createView({ signIn, reading, books, navigation }: ViewPorts): View {
  const { session } = reading;
  // The submitted reading session whose screen the reader left. Not stored:
  // after a restart the app shows the reading session with its assessment again.
  const leftReadingSessionId = signal<string | null>(null);
  // The account whose sign-in the core server confirmed last in this page.
  const confirmedAccountId = signal<string | null>(null);
  signIn.state.subscribe((state) => {
    if (state.kind === "signedIn") {
      confirmedAccountId.value = state.account.id;
    } else if (state.kind === "signedOut") {
      confirmedAccountId.value = null;
    }
  });

  return {
    screen: computed(() =>
      screenFor(
        signIn.state.value,
        session.value,
        leftReadingSessionId.value,
        confirmedAccountId.value,
        navigation.route.value,
      ),
    ),
    checkingNotice: computed(() => (signIn.unanswered.value ? "serverUnreachable" : "serverChecking")),
    bookTitle: computed(() => books.titleOf(bookIdOf(session.value)) ?? ""),
    bookCover: computed(() => books.coverOf(bookIdOf(session.value))),
    elapsed: computed(() => formatElapsed(reading.elapsedMilliseconds.value)),
    readFor: computed(() => {
      const time = readingTimeInWords(reading.elapsedMilliseconds.value, locale.value);
      return time === null ? { message: "readForUnderMinute", values: {} } : { message: "readFor", values: { time } };
    }),
    summaryHint: computed(() => "summaryHint"),
    draft: computed(() => draftOf(session.value)),
    summary: computed(() => summaryOf(session.value)),
    summarySaved: computed(() => summaryIsSaved(session.value, reading.rejections.value)),
    unsentNotice: computed(() => (reading.waitingWrites.value.length > 0 ? "unsentNotice" : null)),
    showBooks: () => {
      const shown = session.peek();
      if (shown.kind === "submitted") {
        leftReadingSessionId.value = shown.id;
      }
      // The reader leaves a screen of the history too, wherever it stands.
      navigation.home();
    },
  };
}
