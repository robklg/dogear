import type { JSX } from "preact";

import type { Logic } from "../logic";
import { around, fill, messages } from "../messages";
import { Cover } from "./ui/Cover";

/** The book of the reading session: its cover, or a plain cover with its title, and its title. */
export function SessionBook({ logic }: { readonly logic: Logic }): JSX.Element {
  const title = logic.view.bookTitle.value;
  return (
    <div class="session-book">
      <Cover url={logic.view.bookCover.value} title={title} />
      <p class="about">{title}</p>
    </div>
  );
}

/** The current book of the books screen, or nothing while there is none. */
export function CurrentBook({ logic }: { readonly logic: Logic }): JSX.Element | null {
  const book = logic.books.current.value;
  return book === null ? null : (
    <div class="session-book">
      <Cover url={logic.books.coverOf(book.id)} title={book.title} />
      <p class="about">{book.title}</p>
    </div>
  );
}

/** How long the reader read, in words. Dots that come and go stand for a number of pages that is not final. */
export function ReadFor({ logic }: { readonly logic: Logic }): JSX.Element {
  const { message, values } = logic.view.readFor.value;
  const text = messages.value[message];
  if (!logic.scanning.sending.value) {
    return <p class="hint">{fill(text, values)}</p>;
  }
  const { before, after } = around(text, "pages");
  return (
    <p class="hint">
      {fill(before, values)}
      <span class="dots" />
      {fill(after, values)}
    </p>
  );
}
