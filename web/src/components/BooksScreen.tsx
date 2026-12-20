import type { JSX } from "preact";

import type { Logic } from "../logic";
import { fill, messages } from "../messages";
import { AddBookForm } from "./AddBookForm";
import { Status } from "./Feedback";
import { ScreenFrame } from "./ScreenFrame";

export function BooksScreen({ logic }: { readonly logic: Logic }): JSX.Element {
  const text = messages.value;
  return (
    <ScreenFrame title={text.booksTitle}>
      <Status message={logic.books.notice.value} />
      <ul class="books">
        {logic.books.list.value.map((book) => (
          <li key={book.id}>
            <span>{book.title}</span>
            <button
              type="button"
              aria-label={fill(text.startReadingBook, { title: book.title })}
              onClick={() => {
                logic.reading.start(book.id);
              }}
            >
              {text.startReading}
            </button>
          </li>
        ))}
      </ul>
      <AddBookForm form={logic.books.form} />
    </ScreenFrame>
  );
}
