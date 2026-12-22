// A language code for a stand-in or a test, where the code is known to be one.
import { languageCodeOf, type LanguageCode } from "../logic/languages";

/** The code of ISO 639-1 that the text names. It throws for a text that names none: the caller knows the code. */
export function knownLanguage(text: string): LanguageCode {
  const code = languageCodeOf(text);
  if (code === null) {
    throw new Error(`${text} is no code of ISO 639-1.`);
  }
  return code;
}
