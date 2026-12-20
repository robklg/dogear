// The logic of the browser app, as the components and main.tsx use it.
import { computed } from "@preact/signals";

import type {
  AccountApi,
  Clock,
  KeyValueStorage,
  ReadingSessionWrites,
  Scheduler,
  UuidSource,
} from "./ports";
import { createReading, recordKey, type Owner, type Reading } from "./reading";
import { ACCOUNT_KEY, createSignIn, type SignIn } from "./sign-in";

export type { DeviceReadingSession, PendingWrite, Rejection } from "./device-record";
export type {
  Account,
  AccountApi,
  Answer,
  Clock,
  Credentials,
  KeyValueStorage,
  ProblemCode,
  ReadingSessionWrites,
  RejectionCode,
  Scheduler,
  UuidSource,
} from "./ports";
export type { Reading } from "./reading";
export type { SignIn, SignInState } from "./sign-in";

export interface LogicPorts {
  readonly api: AccountApi & ReadingSessionWrites;
  readonly storage: KeyValueStorage;
  readonly clock: Clock;
  readonly scheduler: Scheduler;
  readonly newId: UuidSource;
}

export interface Logic {
  readonly signIn: SignIn;
  readonly reading: Reading;
  /** Ask who is signed in and send the pending writes: at the start of the app and when the network returns. */
  readonly wake: () => Promise<void>;
  /**
   * Take over what another tab of the browser stored under the key. With a
   * null key, take over the whole storage: it was cleared, or the page missed
   * the changes of other tabs.
   */
  readonly storageChanged: (key: string | null) => Promise<void>;
}

export function createLogic({ api, storage, clock, scheduler, newId }: LogicPorts): Logic {
  const signIn = createSignIn({ api, storage, scheduler });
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
  const reading = createReading({
    writes: api,
    storage,
    clock,
    scheduler,
    newId,
    owner,
    onNotSignedIn: signIn.expire,
  });

  async function wake(): Promise<void> {
    await signIn.check();
    await reading.flush();
  }

  return {
    signIn,
    reading,
    wake,
    storageChanged: async (key) => {
      const shown = owner.peek();
      if (key === null || key === ACCOUNT_KEY) {
        // Another tab signed an account in or out, or this page missed what
        // other tabs stored: the browser may hold another sign-in.
        const checked = signIn.reload();
        reading.reload();
        await checked;
      } else if (shown !== null && key === recordKey(shown.accountId)) {
        reading.reload();
      } else {
        return;
      }
      await reading.flush();
    },
  };
}
