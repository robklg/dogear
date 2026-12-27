// The challenge of the account: asked for where a screen shows it, kept on the device, and answered only with a
// connection (DEVICE-020, DEVICE-021).
import { computed, effect, signal, type ReadonlySignal } from "@preact/signals";

import { locale } from "../messages";
import { onAnswered } from "./answered-writes";
import { CHANGING } from "./balance";
import {
  bookLineOf,
  booksLineOf,
  shownChallenge,
  submittedLineOf,
  viewOf,
  type ChallengeView,
} from "./challenge-view";
import type { Answer, ChallengeApi, ChallengeChoice, ChallengeOfDay, Clock, KeyValueStorage, Scheduler } from "./ports";
import type { Line } from "./progress";
import { createRead } from "./read";
import type { Reading } from "./reading";
import { forgetChallenge, keepChallenge, keepOpened, storedChallenge, storedOpened } from "./stored-challenge";
import { dayOf } from "./streak";

// The functions are properties, so a component can pass one on as a handler.
export interface ChallengeState {
  /** What the challenge screen shows. */
  readonly view: ReadonlySignal<ChallengeView>;
  /** The line of the books screen, of the book screen and of the submitted screen, each or null. */
  readonly booksLine: ReadonlySignal<Line | null>;
  readonly bookLine: ReadonlySignal<Line | null>;
  readonly submittedLine: ReadonlySignal<Line | null>;
  /** Whether an answer is under way, so another tap does nothing. */
  readonly sending: ReadonlySignal<boolean>;
  /** Whether the last answer was not stored. */
  readonly notSaved: ReadonlySignal<boolean>;
  /** Accept, postpone or skip the offer. */
  readonly answer: (choice: ChallengeChoice) => void;
  /** Answer the shown question of a check with the option at this place. */
  readonly answerQuestion: (option: number) => void;
  /** Go on from an answered question. */
  readonly next: () => void;
  /** Ask the core server again: a change may have changed it. */
  readonly refresh: () => Promise<void>;
  /** Ask once more: when the network returns. */
  readonly wake: () => Promise<void>;
}

/** The screens that show something of a challenge. */
export type ChallengeScreen = "books" | "book" | "challenge" | "submitted";

export interface ChallengePorts {
  readonly api: ChallengeApi;
  readonly storage: KeyValueStorage;
  readonly scheduler: Scheduler;
  readonly reading: Pick<Reading, "accountId" | "pendingWrites">;
  readonly clock: Clock;
  /** The screen that shows something of a challenge, or null. */
  readonly shown: ReadonlySignal<ChallengeScreen | null>;
  /** The book of the book screen, or null. */
  readonly bookId: ReadonlySignal<string | null>;
  readonly titleOf: (bookId: string) => string | null;
  readonly languageOf: (bookId: string) => string | null;
  /** Whether the core server confirmed the sign-in of the account whose record the device shows. */
  readonly maySend: ReadonlySignal<boolean>;
  readonly signedOut: ReadonlySignal<boolean>;
  readonly onNotSignedIn: () => void;
  /** Called when the points of the account may have changed. */
  readonly onEarned: () => void;
  /** Called when the core server stored a postponement or a skip. */
  readonly onSetAside: () => void;
}

// The refusals after which the challenge of the core server is another than the one that shows.
const ASK_AGAIN: readonly string[] = [
  "challenge_unknown",
  "challenge_answered",
  "challenge_replaced",
  "question_unknown",
  "question_answered",
];

export function createChallenge(ports: ChallengePorts): ChallengeState {
  const { api, storage, reading, signedOut, clock } = ports;
  // The date of the device. No timer watches it: it is read anew at each moment at which the app looks again.
  const today = signal(dayOf(clock.now()));
  function lookUpDay(): void {
    today.value = dayOf(clock.now());
  }

  const read = createRead<string, ChallengeOfDay>({
    scheduler: ports.scheduler,
    key: reading.accountId,
    maySend: computed(() => ports.maySend.value && ports.shown.value !== null),
    request: async () => {
      lookUpDay();
      return api.askChallenge(today.peek());
    },
    onNotSignedIn: ports.onNotSignedIn,
    kept: {
      read: (account) => storedChallenge(storage, account),
      write: (account, answer) => {
        // An answer that comes after the sign-out puts nothing back on the device.
        if (!signedOut.peek()) {
          keepChallenge(storage, account, answer);
        }
      },
    },
  });

  async function refresh(): Promise<void> {
    lookUpDay();
    return read.refresh();
  }

  onAnswered(reading, (answered) => {
    if (answered.some(({ kind }) => CHANGING.includes(kind))) {
      void refresh();
    }
  });

  const staying = signal<string | null>(null);
  const answeredIn = signal<string | null>(null);
  const sending = signal(false);
  const notSaved = signal(false);

  // As the balance: from one screen that shows it directly to another, the read stays on and asks here.
  let shownBefore = ports.shown.peek();
  ports.shown.subscribe((shown) => {
    const before = shownBefore;
    shownBefore = shown;
    // What was said on the challenge screen belongs to that visit.
    if (shown !== "challenge") {
      staying.value = null;
      answeredIn.value = null;
      notSaved.value = false;
    }
    if (shown !== null) {
      lookUpDay();
      if (before !== null && before !== shown) {
        void read.refresh();
      }
    }
  });

  const current = computed(() =>
    shownChallenge(
      read.value.value?.challenge,
      { today: today.value, titleOf: ports.titleOf },
      { staying: staying.value, answeredIn: answeredIn.value },
    ),
  );
  const view = computed((): ChallengeView => {
    const challenge = current.value;
    if (challenge !== null) {
      return viewOf(challenge, {
        today: today.value,
        locale: locale.value,
        titleOf: ports.titleOf,
        languageOf: ports.languageOf,
        staying: staying.value,
      });
    }
    if (read.value.value !== null) {
      return { kind: "none" };
    }
    return { kind: read.state.value.kind === "unreachable" ? "unreachable" : "awaited" };
  });

  // Which met challenge the reader saw on the challenge screen.
  const opened = signal<string | null>(null);
  let owner = reading.accountId.peek();
  reading.accountId.subscribe((accountId) => {
    owner = accountId ?? owner;
    opened.value = accountId === null ? null : storedOpened(storage, accountId);
  });
  effect(() => {
    const id = current.value?.id;
    const account = reading.accountId.peek();
    const isSeen = ports.shown.value === "challenge" && view.value.kind === "met";
    if (isSeen && id !== undefined && account !== null && opened.peek() !== id) {
      opened.value = id;
      keepOpened(storage, account, id);
    }
  });
  // A sign-out takes it off the device.
  signedOut.subscribe((out) => {
    if (out && owner !== null) {
      forgetChallenge(storage, owner);
    }
  });

  // A challenge that is met earned points.
  let met: string | null = null;
  read.value.subscribe((answer) => {
    const challenge = answer?.challenge;
    const now = challenge?.state === "met" ? challenge.id : null;
    const isNewlyMet = now !== null && now !== met;
    met = now;
    if (isNewlyMet) {
      ports.onEarned();
    }
  });

  /** Take in what the core server said of an answer. Whether it stored it. */
  function takeIn(answer: Answer<ChallengeOfDay>): boolean {
    switch (answer.kind) {
      case "confirmed":
        lookUpDay();
        read.update(() => answer.data);
        return true;
      case "notSignedIn":
        ports.onNotSignedIn();
        return false;
      case "rejected":
        if (ASK_AGAIN.includes(answer.code)) {
          void refresh();
        } else {
          notSaved.value = true;
        }
        return false;
      case "unreachable":
      case "failed":
        notSaved.value = true;
        return false;
    }
  }

  /** Send an answer at once. It is never stored on the device, and shows only once the core server has stored it. */
  async function send(request: () => Promise<Answer<ChallengeOfDay>>, stored: () => void): Promise<void> {
    const account = reading.accountId.peek();
    if (sending.peek() || account === null) {
      return;
    }
    // Without a confirmed sign-in the app sends nothing.
    if (!ports.maySend.peek()) {
      notSaved.value = true;
      return;
    }
    sending.value = true;
    notSaved.value = false;
    const answer = await request();
    sending.value = false;
    // Another account signed in meanwhile.
    if (reading.accountId.peek() === account && takeIn(answer)) {
      stored();
    }
  }

  return {
    view,
    booksLine: computed(() => booksLineOf(current.value, current.value?.id === opened.value)),
    bookLine: computed(() => bookLineOf(current.value, ports.bookId.value, locale.value)),
    submittedLine: computed(() =>
      submittedLineOf(current.value, current.value?.id === opened.value, locale.value),
    ),
    sending,
    notSaved,
    answer: (choice) => {
      const challenge = current.peek();
      if (challenge === null) {
        return;
      }
      const answeredAt = new Date(clock.now()).toISOString();
      void send(
        async () => api.answerChallenge(challenge.id, { choice, answeredAt }),
        choice === "accepted" ? () => undefined : ports.onSetAside,
      );
    },
    answerQuestion: (option) => {
      const challenge = current.peek();
      const shown = view.peek();
      if (challenge === null || shown.kind !== "question" || shown.question.result !== null || sending.peek()) {
        return;
      }
      staying.value = shown.id;
      answeredIn.value = challenge.id;
      // The points of a check that is met by it show with the balance, which the books screen asks for anew.
      void send(async () => api.answerChallengeQuestion(challenge.id, shown.id, { option }), () => undefined);
    },
    next: () => {
      staying.value = null;
    },
    refresh,
    wake: async () => {
      lookUpDay();
      return read.state.peek().kind === "loaded" ? read.refresh() : read.wake();
    },
  };
}
