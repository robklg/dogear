import type { JSX } from "preact";

import { bookLanguages, languageMessage, type BookForm } from "../logic";
import { messages } from "../messages";
import { Alert, Status } from "./Feedback";

export function AddBookForm({ form }: { readonly form: BookForm }): JSX.Element {
  const text = messages.value;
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
        type="text"
        autocomplete="off"
        value={form.title.value}
        onInput={(event) => {
          form.changeTitle(event.currentTarget.value);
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
      <button type="submit" aria-disabled={form.sending.value}>
        {text[form.action.value]}
      </button>
      <Alert message={form.failure.value} />
      <Status message={form.success.value} />
    </form>
  );
}
