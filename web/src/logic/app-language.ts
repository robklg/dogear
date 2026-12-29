import { computed, signal, type ReadonlySignal } from "@preact/signals";

import { isLocale, locales, type MessageKey } from "../messages";
import { languageCodeOf, languageName, languageOfApp, type LanguageCode } from "./languages";
import { failureMessage } from "./message-keys";
import type { Account, AccountApi } from "./ports";

/** One choice of the app language. */
export interface AppLanguageChoice {
  readonly value: string;
  /** The language in its own name, so a person who cannot read the app finds theirs. */
  readonly name: string;
}

export const appLanguageChoices: readonly AppLanguageChoice[] = locales.map((locale) => ({
  value: languageOfApp(locale),
  name: languageName(languageOfApp(locale), locale),
}));

/** The app language of one account. The account screen and the settings screen of a reader use it. */
export interface AppLanguageEditor {
  /** The value of the choice that holds. Empty for the language of the device. */
  readonly chosen: ReadonlySignal<string>;
  /** Whether a change waits for its answer. */
  readonly pending: ReadonlySignal<boolean>;
  /** Why the last change was not made, or null. The choice shows what the core server holds. */
  readonly failure: ReadonlySignal<MessageKey | null>;
  readonly clearFailure: () => void;
  /** An empty text chooses the language of the device. */
  readonly choose: (value: string) => Promise<void>;
}

export interface AppLanguagePorts {
  readonly api: Pick<AccountApi, "setAppLanguage">;
  /** The account that the editor changes, or null while no account is signed in. */
  readonly accountId: () => string | null;
  /** The app language that the core server holds for the account, or null. */
  readonly held: ReadonlySignal<LanguageCode | null>;
  /** Called with the account as the core server holds it after a change. */
  readonly onConfirmed: (account: Account) => void;
  /** Called when the core server answers a request with "not signed in". */
  readonly onNotSignedIn: () => void;
}

export function createAppLanguageEditor({
  api,
  accountId,
  held,
  onConfirmed,
  onNotSignedIn,
}: AppLanguagePorts): AppLanguageEditor {
  const pending = signal(false);
  const failure = signal<MessageKey | null>(null);
  const chosen = computed(() => {
    const code = held.value;
    return code !== null && isLocale(code) ? code : "";
  });

  return {
    chosen,
    pending,
    failure,
    clearFailure: () => {
      failure.value = null;
    },
    choose: async (value) => {
      const id = accountId();
      if (pending.peek() || value === chosen.peek()) {
        return;
      }
      // Cleared first, so that a screen shows the choice that holds also when the same failure repeats.
      failure.value = null;
      if (id === null) {
        // Nothing is sent before the core server has confirmed the sign-in.
        failure.value = "tryAgainLater";
        return;
      }
      pending.value = true;
      const answer = await api.setAppLanguage(id, languageCodeOf(value));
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
    },
  };
}
