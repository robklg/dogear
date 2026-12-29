import type { JSX } from "preact";
import { useId } from "preact/hooks";

import { everyLanguage, languageCodeOf, languageName, type BookLanguagesEditor } from "../logic";
import { fill, locale, messages } from "../messages";
import { Button } from "./ui/Button";
import { SelectField } from "./ui/Field";
import { Alert } from "./ui/Notice";

interface BookLanguagesProps {
  readonly editor: BookLanguagesEditor;
  /** Names the group: whose book languages these are. */
  readonly title: string;
  /** The level of the heading that shows the title. */
  readonly level: 2 | 3;
}

/** The book languages of one account by name, with the actions to add a language and to remove one. */
export function BookLanguages({ editor, title, level }: BookLanguagesProps): JSX.Element {
  const text = messages.value;
  const titleId = useId();
  const held = editor.languages.value;
  const Heading = level === 2 ? "h2" : "h3";
  const addable = everyLanguage(locale.value).filter((language) => !held.includes(language.code));
  return (
    <section aria-labelledby={titleId} aria-busy={editor.pending.value}>
      <Heading id={titleId}>{title}</Heading>
      <ul class="book-languages">
        {held.map((code) => {
          const name = languageName(code, locale.value);
          return (
            <li key={code}>
              {name}
              {held.length > 1 ? (
                <Button
                  variant="text"
                  waiting={editor.pending.value}
                  press={() => void editor.remove(code)}
                >
                  {fill(text.removeBookLanguage, { language: name })}
                </Button>
              ) : null}
            </li>
          );
        })}
      </ul>
      <SelectField
        label={text.addBookLanguage}
        value=""
        options={[
          { value: "", label: text.chooseBookLanguage },
          ...addable.map((language) => ({ value: language.code, label: language.name })),
        ]}
        onChange={(value) => {
          const code = languageCodeOf(value);
          if (code !== null) {
            void editor.add(code);
          }
        }}
      />
      <Alert message={editor.failure.value} />
    </section>
  );
}
