// What the signed-in account has earned and not spent, and its streak. The core
// server derives both from every reading session, so they are asked for only
// where they show.
import { computed, signal, type ReadonlySignal } from "@preact/signals";

import { locale } from "../messages";
import { onAnswered } from "./answered-writes";
import type { PendingWrite } from "./device-record";
import { numberAsFigure } from "./format";
import type { AccountBalance, BalanceApi, Clock, KeyValueStorage, Scheduler } from "./ports";
import type { Line } from "./progress";
import { createRead } from "./read";
import type { Reading } from "./reading";
import { forgetBalance, keepBalance, storedBalance } from "./stored-balance";
import { dayOf, stands, streakLine } from "./streak";

// The functions are properties, so a component can pass one on as a handler.
export interface Balance {
  /** The balance in a sentence, or null while it is zero or unknown. */
  readonly line: ReadonlySignal<Line | null>;
  /** The streak that stands in a sentence, or null while there is none or it is unknown. */
  readonly streak: ReadonlySignal<Line | null>;
  /** The same sentence where the day of the submitted reading session is the last of the streak, or null. */
  readonly streakOfSession: ReadonlySignal<Line | null>;
  /** Ask the core server again: a change may have changed it. */
  readonly refresh: () => Promise<void>;
  /** Ask once more: when the network returns. */
  readonly wake: () => Promise<void>;
  /** Take over a balance that another answer of the core server told. */
  readonly tell: (points: number) => void;
}

export interface BalancePorts {
  readonly api: BalanceApi;
  readonly storage: KeyValueStorage;
  readonly scheduler: Scheduler;
  readonly reading: Pick<Reading, "accountId" | "pendingWrites">;
  readonly clock: Clock;
  /** The screen that shows the balance, or null. */
  readonly shown: ReadonlySignal<"books" | "submitted" | null>;
  /** The start of the submitted reading session, or null where none is shown. */
  readonly submittedStart: ReadonlySignal<string | null>;
  /** Whether the core server confirmed the sign-in of the account whose record the device shows. */
  readonly maySend: ReadonlySignal<boolean>;
  readonly signedOut: ReadonlySignal<boolean>;
  readonly onNotSignedIn: () => void;
}

/** The writes whose answer changes what a reading session earned. */
export const CHANGING: readonly PendingWrite["kind"][] = ["summary", "answer", "readingTime", "pagesComplete"];

/** A reading interval that ended can make a streak day before the hand-in, and a discard takes it back. */
const CHANGING_BALANCE: readonly PendingWrite["kind"][] = [...CHANGING, "stop", "timer", "discard"];

export function createBalance(ports: BalancePorts): Balance {
  const { api, storage, reading, signedOut, clock } = ports;
  // The date of the device. No timer watches it: it is read anew at each moment at which the app looks again.
  const today = signal(dayOf(clock.now()));
  function lookUpDay(): void {
    today.value = dayOf(clock.now());
  }

  const read = createRead<string, AccountBalance>({
    scheduler: ports.scheduler,
    key: reading.accountId,
    maySend: computed(() => ports.maySend.value && ports.shown.value !== null),
    request: async () => {
      const answer = await api.getBalance();
      lookUpDay();
      return answer;
    },
    onNotSignedIn: ports.onNotSignedIn,
    kept: {
      read: (account) => storedBalance(storage, account),
      write: (account, balance) => {
        // An answer that comes after the sign-out puts nothing back on the device.
        if (!signedOut.peek()) {
          keepBalance(storage, account, balance);
        }
      },
    },
  });

  async function refresh(): Promise<void> {
    lookUpDay();
    return read.refresh();
  }

  onAnswered(reading, (answered) => {
    if (answered.some(({ kind }) => CHANGING_BALANCE.includes(kind))) {
      void refresh();
    }
  });

  // The read asks by itself when a screen starts to show the balance. From one such screen directly
  // to the other it stays on, so that opening asks here: pages read meanwhile can have changed it.
  let shownBefore = ports.shown.peek();
  ports.shown.subscribe((shown) => {
    const before = shownBefore;
    shownBefore = shown;
    if (shown !== null) {
      lookUpDay();
      if (before !== null && before !== shown) {
        void read.refresh();
      }
    }
  });

  // A sign-out takes it off the device.
  let owner = reading.accountId.peek();
  reading.accountId.subscribe((accountId) => {
    owner = accountId ?? owner;
  });
  signedOut.subscribe((out) => {
    if (out && owner !== null) {
      forgetBalance(storage, owner);
    }
  });

  const streak = computed(() => {
    const kept = read.value.value?.streak;
    return kept !== undefined && stands(kept, today.value) ? streakLine(kept, locale.value) : null;
  });

  return {
    line: computed(() => {
      const balance = read.value.value?.points ?? 0;
      return balance === 0
        ? null
        : {
            message: balance === 1 ? "balanceOne" : "balanceMany",
            values: { count: numberAsFigure(balance, locale.value) },
          };
    }),
    streak,
    tell: (points) => {
      read.update((balance) => ({ ...balance, points }));
    },
    streakOfSession: computed(() => {
      const start = ports.submittedStart.value;
      return start !== null && read.value.value?.streak?.lastDay === dayOf(Date.parse(start)) ? streak.value : null;
    }),
    refresh,
    wake: async () => {
      lookUpDay();
      return read.state.peek().kind === "loaded" ? read.refresh() : read.wake();
    },
  };
}
