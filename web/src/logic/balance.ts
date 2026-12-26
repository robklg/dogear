// What the signed-in account has earned and not spent. The core server derives
// it from every reading session, so it is asked for only where it shows.
import { computed, type ReadonlySignal } from "@preact/signals";

import { locale } from "../messages";
import { onAnswered } from "./answered-writes";
import type { PendingWrite } from "./device-record";
import { numberAsFigure } from "./format";
import type { BalanceApi, KeyValueStorage, Scheduler } from "./ports";
import type { Line } from "./progress";
import { createRead } from "./read";
import type { Reading } from "./reading";
import { forgetBalance, keepBalance, storedBalance } from "./stored-balance";

// The functions are properties, so a component can pass one on as a handler.
export interface Balance {
  /** The balance in a sentence, or null while it is zero or unknown. */
  readonly line: ReadonlySignal<Line | null>;
  /** Ask the core server again: a change may have changed it. */
  readonly refresh: () => Promise<void>;
  /** Ask once more: when the network returns. */
  readonly wake: () => Promise<void>;
}

export interface BalancePorts {
  readonly api: BalanceApi;
  readonly storage: KeyValueStorage;
  readonly scheduler: Scheduler;
  readonly reading: Pick<Reading, "accountId" | "pendingWrites">;
  /** Whether a screen shows the balance. */
  readonly shown: ReadonlySignal<boolean>;
  /** Whether the core server confirmed the sign-in of the account whose record the device shows. */
  readonly maySend: ReadonlySignal<boolean>;
  readonly signedOut: ReadonlySignal<boolean>;
  readonly onNotSignedIn: () => void;
}

/** The writes whose answer changes what a reading session earned. */
const CHANGING: readonly PendingWrite["kind"][] = ["summary", "answer", "readingTime", "pagesComplete"];

export function createBalance(ports: BalancePorts): Balance {
  const { api, storage, reading, signedOut } = ports;

  const points = createRead<string, number>({
    scheduler: ports.scheduler,
    key: reading.accountId,
    maySend: computed(() => ports.maySend.value && ports.shown.value),
    request: async () => api.getBalance(),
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

  onAnswered(reading, (answered) => {
    if (answered.some(({ kind }) => CHANGING.includes(kind))) {
      void points.refresh();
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

  return {
    line: computed(() => {
      const balance = points.value.value ?? 0;
      return balance === 0
        ? null
        : {
            message: balance === 1 ? "balanceOne" : "balanceMany",
            values: { count: numberAsFigure(balance, locale.value) },
          };
    }),
    refresh: points.refresh,
    wake: async () => (points.state.peek().kind === "loaded" ? points.refresh() : points.wake()),
  };
}
