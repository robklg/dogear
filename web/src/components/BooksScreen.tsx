import type { JSX } from "preact";

import type { Logic } from "../logic";
import { fill, messages } from "../messages";
import { AddBookForm } from "./AddBookForm";
import { FindBookForm } from "./FindBookForm";
import { Button } from "./ui/Button";
import { Cover } from "./ui/Cover";
import { Status } from "./ui/Notice";
import { ScreenFrame } from "./ui/ScreenFrame";

export function BooksScreen({ logic }: { readonly logic: Logic }): JSX.Element {
  const text = messages.value;
  return (
    <ScreenFrame title={text.booksTitle}>
      <Status message={logic.books.notice.value} />
      <ul>
        {logic.books.list.value.map((book) => {
          const coverUrl = logic.books.coverOf(book.id);
          return (
            <li key={book.id} class="book">
              {coverUrl === null ? null : <Cover url={coverUrl} />}
              <span class="about">{book.title}</span>
              <Button
                name={fill(text.startReadingBook, { title: book.title })}
                press={() => {
                  logic.reading.start(book.id);
                }}
              >
                {text.startReading}
              </Button>
            </li>
          );
        })}
      </ul>
      <FindBookForm search={logic.books.search} />
      <AddBookForm form={logic.books.form} />
    </ScreenFrame>
  );
}
