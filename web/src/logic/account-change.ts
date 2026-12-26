// What the editors of the theme and of the goals have in common: a change is sent
// for the signed-in account, and its answer counts only while that account is signed in.
import { signal, type ReadonlySignal } from "@preact/signals";

import type { MessageKey } from "../messages";
import { failureMessage } from "./message-keys";
import type { Account, Answer } from "./ports";

export interface AccountChangePorts {
  /** The account that the editor changes, or null while no account is signed in. */
  readonly accountId: () => string | null;
  /** Called with the account as the core server holds it after a change. */
  readonly onConfirmed: (account: Account) => void;
  /** Called when the core server answers a request with "not signed in". */
  readonly onNotSignedIn: () => void;
}

export interface AccountChange {
  /** Whether a change waits for its answer. */
  readonly pending: ReadonlySignal<boolean>;
  /** Why the last change was not made, or null. */
  readonly failure: ReadonlySignal<MessageKey | null>;
  /** Forget the failure: an editor outlives a sign-out, and a screen that starts anew shows none. */
  readonly clearFailure: () => void;
  /** Send a change. Null where nothing is sent, or where the answer is not for the signed-in account. */
  readonly send: (request: (accountId: string) => Promise<Answer<Account>>) => Promise<Answer<Account> | null>;
}

export function createAccountChange({ accountId, onConfirmed, onNotSignedIn }: AccountChangePorts): AccountChange {
  const pending = signal(false);
  const failure = signal<MessageKey | null>(null);
  return {
    pending,
    failure,
    clearFailure: () => {
      failure.value = null;
    },
    send: async (request) => {
      const id = accountId();
      // Cleared first, so that a screen shows the choice that holds also when the same failure repeats.
      failure.value = null;
      if (id === null) {
        // Nothing is sent before the core server has confirmed the sign-in.
        failure.value = "tryAgainLater";
        return null;
      }
      pending.value = true;
      const answer = await request(id);
      pending.value = false;
      // Another account is signed in now: the answer is not for this editor.
      if (id !== accountId()) {
        return null;
      }
      failure.value = failureMessage(answer);
      if (answer.kind === "confirmed") {
        onConfirmed(answer.data);
      } else if (answer.kind === "notSignedIn") {
        onNotSignedIn();
      }
      return answer;
    },
  };
}
