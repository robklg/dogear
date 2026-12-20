import { computed, effect, signal } from "@preact/signals";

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

/** The text with each placeholder, a name in braces, replaced by its value. */
export function fill(text: string, values: Readonly<Record<string, string>>): string {
  return text.replace(/\{(\w+)\}/g, (placeholder, name: string) => values[name] ?? placeholder);
}

/** Keep the language of a document that of the locale. The returned function ends it. */
export function followLocale(root: { lang: string }): () => void {
  return effect(() => {
    root.lang = locale.value;
  });
}
