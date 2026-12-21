import type { JSX } from "preact";
import { useLayoutEffect, useRef } from "preact/hooks";

import { bookLanguages, languageMessage, type BookForm } from "../logic";
import { fill, messages } from "../messages";
import { Cover } from "./Cover";
import { Alert, Status } from "./Feedback";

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
      <label for="book-title">{text.bookTitle}</label>
      <input
        id="book-title"
        ref={title}
        type="text"
        autocomplete="off"
        value={form.title.value}
        onInput={(event) => {
          form.changeTitle(event.currentTarget.value);
        }}
      />
      <label for="book-author">{text.bookAuthor}</label>
      <input
        id="book-author"
        type="text"
        autocomplete="off"
        value={form.author.value}
        onInput={(event) => {
          form.changeAuthor(event.currentTarget.value);
        }}
      />
      <label for="book-language">{text.bookLanguage}</label>
      <select
        id="book-language"
        value={form.language.value}
        onChange={(event) => {
          form.changeLanguage(event.currentTarget.value);
        }}
      >
        {bookLanguages.map((language) => (
          <option key={language} value={language}>
            {text[languageMessage[language]]}
          </option>
        ))}
      </select>
      <label for="book-page-count">{text.bookPageCount}</label>
      <input
        id="book-page-count"
        type="text"
        inputmode="numeric"
        autocomplete="off"
        value={form.pageCount.value}
        onInput={(event) => {
          form.changePageCount(event.currentTarget.value);
        }}
      />
      {form.pageCountChoices.value.length === 0 ? null : (
        <div role="group" aria-labelledby="page-count-choices" class="choices">
          <p id="page-count-choices" class="hint">
            {text.pageCountChoices}
          </p>
          {form.pageCountChoices.value.map((count) => (
            <button
              key={count}
              type="button"
              aria-label={fill(text.usePageCount, { count: String(count) })}
              onClick={() => {
                form.choosePageCount(count);
              }}
            >
              {count}
            </button>
          ))}
        </div>
      )}
      {coverUrl === null ? null : (
        <div class="chosen-cover">
          <Cover url={coverUrl} description={text.chosenCover} />
          <button type="button" onClick={form.leaveOutCover}>
            {text.leaveOutCoverAction}
          </button>
        </div>
      )}
      <button type="submit" aria-disabled={form.sending.value}>
        {text[form.action.value]}
      </button>
      <Alert message={form.failure.value} />
      <Status message={form.success.value} />
    </form>
  );
}
