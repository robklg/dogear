import type { JSX } from "preact";

import { flagOf, languageName, type Logic } from "../logic";
import { locale, messages } from "../messages";
import { Chip } from "./ui/Chip";

/** "Any language" and the book languages of the account, each as the flag of its language; a tap chooses it and searches. */
export function LanguageFlags({ search }: { readonly search: Logic["books"]["search"] }): JSX.Element {
  const text = messages.value;
  const chosen = search.language.value;
  return (
    <div class="chips" role="group" aria-label={text.searchLanguageLabel}>
      <Chip
        label={text.anyLanguage}
        pressed={chosen === null}
        press={() => {
          search.chooseLanguage(null);
        }}
      />
      {search.languageOptions.value.map((code) => {
        const name = languageName(code, locale.value);
        return (
          <Chip
            key={code}
            label={flagOf(code)}
            name={name}
            pressed={chosen === code}
            press={() => {
              search.chooseLanguage(code);
            }}
          />
        );
      })}
    </div>
  );
}
