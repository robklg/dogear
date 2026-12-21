import type { JSX } from "preact";
import { useLayoutEffect, useRef } from "preact/hooks";

import { bookLanguages, languageMessage, type BookForm } from "../logic";
import { fill, messages } from "../messages";
import { Button } from "./ui/Button";
import { Cover } from "./ui/Cover";
import { SelectField, TextField } from "./ui/Field";
import { Alert, Status } from "./ui/Notice";

export function AddBookForm({ form }: { readonly form: BookForm }): JSX.Element {
  const text = messages.value;
  const fills = form.fills.value;
  const coverUrl = form.coverUrl.value;
  const title = useRef<HTMLInputElement>(null);
  const filledBefore = useRef(fills);
  // A candidate that fills the form takes the focus to the first value to check.
  useLayoutEffect(() => {
    if (filledBefore.current !== fills) {
      filledBefore.current = fills;
      title.current?.focus();
    }
  }, [fills]);
  return (
    <form
      aria-labelledby="add-book-title"
      onSubmit={(event) => {
        event.preventDefault();
        void form.submit();
      }}
    >
      <h2 id="add-book-title">{text.addBookTitle}</h2>
      <TextField
        label={text.bookTitle}
        field={title}
        autocomplete="off"
        value={form.title.value}
        onChange={form.changeTitle}
      />
      <TextField label={text.bookAuthor} autocomplete="off" value={form.author.value} onChange={form.changeAuthor} />
      <SelectField
        label={text.bookLanguage}
        value={form.language.value}
        options={bookLanguages.map((language) => ({ value: language, label: text[languageMessage[language]] }))}
        onChange={form.changeLanguage}
      />
      <TextField
        label={text.bookPageCount}
        inputmode="numeric"
        autocomplete="off"
        value={form.pageCount.value}
        onChange={form.changePageCount}
      />
      {form.pageCountChoices.value.length === 0 ? null : (
        <div role="group" aria-labelledby="page-count-choices" class="row">
          <p id="page-count-choices" class="hint">
            {text.pageCountChoices}
          </p>
          {form.pageCountChoices.value.map((count) => (
            <Button
              key={count}
              name={fill(text.usePageCount, { count: String(count) })}
              press={() => {
                form.choosePageCount(count);
              }}
            >
              {count}
            </Button>
          ))}
        </div>
      )}
      {coverUrl === null ? null : (
        <div class="row">
          <Cover url={coverUrl} description={text.chosenCover} />
          <Button variant="text" press={form.leaveOutCover}>
            {text.leaveOutCoverAction}
          </Button>
        </div>
      )}
      <Button sendsForm waiting={form.sending.value}>
        {text[form.action.value]}
      </Button>
      <Alert message={form.failure.value} />
      <Status message={form.success.value} />
    </form>
  );
}
