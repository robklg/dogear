import { computed, signal } from "@preact/signals";

import { en, type Messages } from "./en";
import { nl } from "./nl";

export type { MessageKey, Messages } from "./en";

const catalogs = { en, nl } as const satisfies Record<string, Messages>;

export type Locale = keyof typeof catalogs;

export const locale = signal<Locale>("en");

/** The user-facing text in the current locale. */
export const messages = computed<Messages>(() => catalogs[locale.value]);

/** The first locale of the app among the languages a user prefers. */
export function localeFor(languages: readonly string[]): Locale {
  for (const language of languages) {
    const code = language.toLowerCase().split("-")[0];
    if (code === "nl" || code === "en") {
      return code;
    }
  }
  return "en";
}
