import { computed, signal, type ReadonlySignal } from "@preact/signals";

import { locale, type MessageKey } from "../messages";
import type { Navigation } from "./navigation";
import type { SignIn } from "./sign-in";

// The functions are properties, so a component can pass one on as a handler.
export interface SignOut {
  /** The name of the account whose screens the app shows: the one that is signed in, or signed in last. Or null. */
  readonly accountName: ReadonlySignal<string | null>;
  /** The first letter of that name, in capitals, or null. */
  readonly accountInitial: ReadonlySignal<string | null>;
  /** Why the last sign-out did not succeed, or null. */
  readonly failure: ReadonlySignal<MessageKey | null>;
  /** The account stays signed in until the core server confirms the sign-out. */
  readonly signOut: () => Promise<void>;
}

export function createSignOut(
  signIn: Pick<SignIn, "state" | "signOut">,
  navigation: Pick<Navigation, "home">,
): SignOut {
  const failure = signal<MessageKey | null>(null);
  const accountName = computed(() => {
    const state = signIn.state.value;
    switch (state.kind) {
      case "signedIn":
        return state.account.name;
      case "unknown":
        return state.lastAccount?.name ?? null;
      case "signedOut":
        return null;
    }
  });
  const accountInitial = computed(() => {
    const first = Array.from(accountName.value ?? "")[0];
    return first === undefined ? null : first.toLocaleUpperCase(locale.value);
  });
  accountName.subscribe(() => {
    failure.value = null;
  });

  return {
    accountName,
    accountInitial,
    failure,
    signOut: async () => {
      failure.value = null;
      const answer = await signIn.signOut();
      failure.value = answer.kind === "confirmed" ? null : "signOutFailed";
      if (answer.kind === "confirmed") {
        // The next sign-in starts at the books.
        navigation.home();
      }
    },
  };
}
