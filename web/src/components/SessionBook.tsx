import type { JSX } from "preact";

import type { Logic } from "../logic";
import { around, fill, messages } from "../messages";
import { Cover } from "./ui/Cover";

/** The book of the reading session: its cover, or a plain cover with its title, and its title. */
export function SessionBook({ logic }: { readonly logic: Logic }): JSX.Element {
  const title = logic.view.bookTitle.value;
  return (
    <div class="session-book">
      <Cover url={logic.view.bookCover.value} title={title} bookId={logic.view.bookId.value} />
      <p class="about">{title}</p>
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
