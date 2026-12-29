import { computed, signal, type ReadonlySignal } from "@preact/signals";

import type { MessageKey } from "../messages";
import type { LanguageCode } from "./languages";
import { failureMessage } from "./message-keys";
import type { Account, AccountApi } from "./ports";

/** One editor of the book languages of one account. The account screen and the settings screen of a reader use it. */
export interface BookLanguagesEditor {
  /** The languages as the core server holds them, the first one first. The language of the app stands alone while the account has none. */
  readonly languages: ReadonlySignal<readonly LanguageCode[]>;
  /** Whether a change waits for its answer. */
  readonly pending: ReadonlySignal<boolean>;
  /** Why the last change was not made, or null. The languages show what the core server holds. */
  readonly failure: ReadonlySignal<MessageKey | null>;
  readonly clearFailure: () => void;
  /** Add a language last. Nothing happens for a language that the list holds. */
  readonly add: (code: LanguageCode) => Promise<void>;
  /** Remove a language. Nothing happens for the only one. */
  readonly remove: (code: LanguageCode) => Promise<void>;
}

export interface BookLanguagesPorts {
  readonly api: Pick<AccountApi, "setBookLanguages">;
  /** The account that the editor changes, or null while no account is signed in. */
  readonly accountId: () => string | null;
  /** The book languages that the core server holds for the account. Empty while it has none. */
  readonly held: ReadonlySignal<readonly LanguageCode[]>;
  /** The language of the app, which stands for an account without book languages. */
  readonly fallback: ReadonlySignal<LanguageCode>;
  /** Called with the account as the core server holds it after a change. */
  readonly onConfirmed: (account: Account) => void;
  /** Called when the core server answers a request with "not signed in". */
  readonly onNotSignedIn: () => void;
}

export function createBookLanguagesEditor({
  api,
  accountId,
  held,
  fallback,
  onConfirmed,
  onNotSignedIn,
}: BookLanguagesPorts): BookLanguagesEditor {
  const pending = signal(false);
  const failure = signal<MessageKey | null>(null);
  const languages = computed(() => (held.value.length > 0 ? held.value : [fallback.value]));

  async function change(next: readonly LanguageCode[]): Promise<void> {
    const id = accountId();
    if (pending.peek()) {
      return;
    }
    if (id === null) {
      // Nothing is sent before the core server has confirmed the sign-in.
      failure.value = "tryAgainLater";
      return;
    }
    failure.value = null;
    pending.value = true;
    const answer = await api.setBookLanguages(id, next);
    pending.value = false;
    // Another account is signed in now: the answer is not for this editor.
    if (id !== accountId()) {
      return;
    }
    failure.value = failureMessage(answer);
    if (answer.kind === "confirmed") {
      onConfirmed(answer.data);
    } else if (answer.kind === "notSignedIn") {
      onNotSignedIn();
    }
  }

  return {
    languages,
    pending,
    failure,
    clearFailure: () => {
      failure.value = null;
    },
    add: async (code) => {
      if (!languages.peek().includes(code)) {
        await change([...languages.peek(), code]);
      }
    },
    remove: async (code) => {
      const current = languages.peek();
      if (current.length > 1 && current.includes(code)) {
        await change(current.filter((other) => other !== code));
      }
    },
  };
}
