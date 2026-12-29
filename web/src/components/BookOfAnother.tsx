import type { JSX } from "preact";

import { namesInWords, type Logic } from "../logic";
import { fill, locale, messages } from "../messages";
import { Button } from "./ui/Button";

/** Whose a book of another account is, in words (SCREEN-096). */
function whoseBook(names: readonly string[]): string {
  const text = messages.value;
  return names.length === 0 ? text.bookOfNobody : fill(text.bookOf, { names: namesInWords(names, locale.value) });
}

/** Whether the current book is one of the account, also while there is none. */
export function isOwnCurrent({ books }: Logic): boolean {
  return books.belongsTo(books.current.value?.id ?? null) === null;
}

/** The name of a button that says whose the book is, after what it does (SCREEN-096). */
export function nameWithWhose(does: string, names: readonly string[] | null): string {
  return names === null ? does : fill(messages.value.nameOfBookOfAnother, { does, whose: whoseBook(names) });
}

/** The line that says whose book it is, or nothing for a book of one's own. */
export function WhoseBook({ names }: { readonly names: readonly string[] | null }): JSX.Element | null {
  return names === null ? null : <p class="whose">{whoseBook(names)}</p>;
}

/** In place of a start in a book of another account: the way to make it one's own (SCREEN-097). */
export function AddAsOwn({ add }: { readonly add: () => void }): JSX.Element {
  const text = messages.value;
  return (
    <section class="part">
      <p>{text.addAsOwnHint}</p>
      <div class="choices">
        <Button press={add}>{text.addAsOwnAction}</Button>
      </div>
    </section>
  );
}
