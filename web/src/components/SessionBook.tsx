import type { JSX } from "preact";

import type { Logic } from "../logic";
import { fill, messages } from "../messages";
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

/** How long the reader read, in words. */
export function ReadFor({ logic }: { readonly logic: Logic }): JSX.Element {
  const { message, values } = logic.view.readFor.value;
  return <p class="hint">{fill(messages.value[message], values)}</p>;
}
