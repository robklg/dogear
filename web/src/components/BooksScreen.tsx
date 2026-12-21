import type { JSX } from "preact";

import type { Logic } from "../logic";
import { fill, messages } from "../messages";
import { AddBookForm } from "./AddBookForm";
import { Cover } from "./Cover";
import { Status } from "./Feedback";
import { FindBookForm } from "./FindBookForm";
import { ScreenFrame } from "./ScreenFrame";

export function BooksScreen({ logic }: { readonly logic: Logic }): JSX.Element {
  const text = messages.value;
  return (
    <ScreenFrame title={text.booksTitle}>
      <Status message={logic.books.notice.value} />
      <ul class="books">
        {logic.books.list.value.map((book) => {
          const coverUrl = logic.books.coverOf(book.id);
          return (
            <li key={book.id}>
              <span class="book">
                {coverUrl === null ? null : <Cover url={coverUrl} />}
                <span>{book.title}</span>
              </span>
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
          );
        })}
      </ul>
      <FindBookForm search={logic.books.search} />
      <AddBookForm form={logic.books.form} />
    </ScreenFrame>
  );
}
