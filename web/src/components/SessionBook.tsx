import type { JSX } from "preact";

import type { Logic } from "../logic";
import { fill, messages } from "../messages";
import { Cover } from "./ui/Cover";

/** The book of the reading session: its cover, where it has one, and its title. */
export function SessionBook({ logic }: { readonly logic: Logic }): JSX.Element {
  const coverUrl = logic.view.bookCover.value;
  return (
    <div class="session-book">
      {coverUrl === null ? null : <Cover url={coverUrl} />}
      <p class="about">{logic.view.bookTitle.value}</p>
    </div>
  );
}

/** How long the reader read, in words. */
export function ReadFor({ logic }: { readonly logic: Logic }): JSX.Element {
  const { message, values } = logic.view.readFor.value;
  return <p class="hint">{fill(messages.value[message], values)}</p>;
}
