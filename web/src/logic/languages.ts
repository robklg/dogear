// The one module that knows the list of ISO 639-1 codes. A code that crosses
// a boundary becomes a `LanguageCode` here and nowhere else.
import ISO6391 from "iso-639-1";

import type { Locale } from "../messages";

declare const brand: unique symbol;

/** A code of ISO 639-1 in lower case. Only `languageCodeOf` makes one. */
export type LanguageCode = string & { readonly [brand]: "LanguageCode" };

/** The code that the text names, or null when the text is no code of ISO 639-1. */
export function languageCodeOf(text: string): LanguageCode | null {
  const code = text.trim().toLowerCase();
  // The check of the library is a type predicate on its own union of codes.
  return ISO6391.validate(code) ? (code as LanguageCode) : null;
}

/** The language of the app as a code. Every locale of the app is a code of ISO 639-1, so a locale that is none is a defect. */
export function languageOfApp(locale: Locale): LanguageCode {
  const code = languageCodeOf(locale);
  if (code === null) {
    throw new Error(`The locale ${locale} is no code of ISO 639-1.`);
  }
  return code;
}

/** Whether a value from outside is a code of ISO 639-1 in lower case, as `languageCodeOf` makes it. */
export function isLanguageCode(value: unknown): value is LanguageCode {
  return typeof value === "string" && languageCodeOf(value) === value;
}

/** The name of a language in the language of the app, or its code where the browser has no name. */
export function languageName(code: LanguageCode, locale: Locale): string {
  return namesIn(locale).of(code) ?? code;
}

const displayNames = new Map<Locale, Intl.DisplayNames>();

function namesIn(locale: Locale): Intl.DisplayNames {
  const known = displayNames.get(locale);
  if (known !== undefined) {
    return known;
  }
  const names = new Intl.DisplayNames([locale], { type: "language", fallback: "code" });
  displayNames.set(locale, names);
  return names;
}

export interface Language {
  readonly code: LanguageCode;
  readonly name: string;
}

/** Every language of ISO 639-1 with its name in the language of the app, sorted by name. */
export function everyLanguage(locale: Locale): readonly Language[] {
  return ISO6391.getAllCodes()
    .flatMap((text) => {
      const code = languageCodeOf(text);
      return code === null ? [] : [{ code, name: languageName(code, locale) }];
    })
    .sort((one, other) => one.name.localeCompare(other.name, locale));
}
