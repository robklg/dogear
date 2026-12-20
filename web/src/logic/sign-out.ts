import { computed, signal, type ReadonlySignal } from "@preact/signals";

import type { MessageKey } from "../messages";
import type { SignIn } from "./sign-in";

// The functions are properties, so a component can pass one on as a handler.
export interface SignOut {
  /** The name of the account whose sign-in the core server confirmed, or null. */
  readonly accountName: ReadonlySignal<string | null>;
  /** Why the last sign-out did not succeed, or null. */
  readonly failure: ReadonlySignal<MessageKey | null>;
  /** The account stays signed in until the core server confirms the sign-out. */
  readonly signOut: () => Promise<void>;
}

export function createSignOut(signIn: Pick<SignIn, "state" | "signOut">): SignOut {
  const failure = signal<MessageKey | null>(null);
  const accountName = computed(() => {
    const state = signIn.state.value;
    return state.kind === "signedIn" ? state.account.name : null;
  });
  accountName.subscribe(() => {
    failure.value = null;
  });

  return {
    accountName,
    failure,
    signOut: async () => {
      failure.value = null;
      const answer = await signIn.signOut();
      failure.value = answer.kind === "confirmed" ? null : "signOutFailed";
    },
  };
}
