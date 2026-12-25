import { computed, effect, signal } from "@preact/signals";

import { en, type Messages } from "./en";
import { nl } from "./nl";

export type { MessageKey, Messages } from "./en";

const catalogs = { en, nl } as const satisfies Record<string, Messages>;

export type Locale = keyof typeof catalogs;

/** Whether the app has text for the language of this code. */
export function isLocale(code: string | undefined): code is Locale {
  return code !== undefined && Object.hasOwn(catalogs, code);
}

/** The locales that have a catalog. */
export const locales: readonly Locale[] = Object.keys(catalogs).filter(isLocale);

export const locale = signal<Locale>("en");

/** The user-facing text in the current locale. */
export const messages = computed<Messages>(() => catalogs[locale.value]);

/** The first locale of the app among the languages a user prefers. */
export function localeFor(languages: readonly string[]): Locale {
  for (const language of languages) {
    const code = language.toLowerCase().split("-")[0];
    if (isLocale(code)) {
      return code;
    }
  }
  return "en";
}

/** The text with each placeholder, a name in braces, replaced by its value. */
export function fill(text: string, values: Readonly<Record<string, string>>): string {
  return text.replace(/\{(\w+)\}/g, (placeholder, name: string) => values[name] ?? placeholder);
}

/** The text before and after the first placeholder of this name, so that a component can set the value apart. */
export function around(text: string, name: string): { readonly before: string; readonly after: string } {
  const [before = "", ...rest] = text.split(`{${name}}`);
  return { before, after: rest.join(`{${name}}`) };
}

/** Keep the language of a document that of the locale. The returned function ends it. */
export function followLocale(root: { lang: string }): () => void {
  return effect(() => {
    root.lang = locale.value;
  });
}
