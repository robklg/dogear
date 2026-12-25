import type { JSX } from "preact";

import type { Logic, ShownBookmark } from "../logic";
import { fill, messages } from "../messages";
import { changeScreen } from "../motion";
import { CurrentBook } from "./SessionBook";
import { Status } from "./ui/Notice";
import { ScreenFrame } from "./ui/ScreenFrame";

/** When the reader last read in the book, how long, and what happened. */
function LastTime({ shown }: { readonly shown: ShownBookmark }): JSX.Element {
  const text = messages.value;
  const { moment, readFor, retelling, notice } = shown;
  return (
    <section>
      <h2>{text.bookLastTime}</h2>
      <p class="hint">{moment}</p>
      <p class="hint">{fill(text[readFor.message], readFor.values)}</p>
      {retelling === null ? null : <p>{retelling}</p>}
      <Status message={notice} />
    </section>
  );
}

/** Where the reader is, and what they read last. */
function Place({ shown }: { readonly shown: ShownBookmark | null }): JSX.Element | null {
  if (shown === null) {
    return null;
  }
  const { page } = shown;
  return (
    <>
      {page === null ? null : <p>{fill(messages.value[page.message], page.values)}</p>}
      <LastTime shown={shown} />
    </>
  );
}

/** A book that the reader has read in before: where they are, and the action to go on reading. */
export function BookScreen({ logic }: { readonly logic: Logic }): JSX.Element {
  const text = messages.value;
  const { bookmarks, books, navigation } = logic;
  const title = books.current.value?.title ?? "";
  return (
    <ScreenFrame
      title={text.bookScreenTitle}
      back={navigation.back}
      primary={{
        label: text.startReading,
        name: fill(text.startReadingBook, { title }),
        act: () => {
          changeScreen(bookmarks.start);
        },
      }}
    >
      <CurrentBook logic={logic} />
      <Place shown={bookmarks.shown.value} />
    </ScreenFrame>
  );
}
