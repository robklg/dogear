import type { JSX } from "preact";

import type { Logic, ShownBookmark } from "../logic";
import { fill, messages } from "../messages";
import { changeScreen } from "../motion";
import { DeleteBook } from "./DeleteBook";
import { ReadingTime } from "./ReadingTime";
import { CurrentBook } from "./SessionBook";
import { Button } from "./ui/Button";
import { Status } from "./ui/Notice";
import { ScreenFrame } from "./ui/ScreenFrame";

/** When the reader last read in the book, how long, and what happened. */
function LastTime({ logic, shown }: { readonly logic: Logic; readonly shown: ShownBookmark }): JSX.Element {
  const text = messages.value;
  const { moment, readFor, time, retelling, notice, score } = shown;
  return (
    <section>
      <h2>{text.bookLastTime}</h2>
      <p class="hint">{moment}</p>
      <p class="hint">{fill(text[readFor.message], readFor.values)}</p>
      <ReadingTime logic={logic} time={time} />
      {score === null ? null : <p>{fill(text[score.message], score.values)}</p>}
      {retelling === null ? null : <p>{retelling}</p>}
      <Status message={notice} />
    </section>
  );
}

/** Where the reader is, and what they read last. */
function Place({ logic, shown }: { readonly logic: Logic; readonly shown: ShownBookmark | null }): JSX.Element | null {
  if (shown === null) {
    return null;
  }
  const { page } = shown;
  return (
    <>
      {page === null ? null : <p>{fill(messages.value[page.message], page.values)}</p>}
      <LastTime logic={logic} shown={shown} />
    </>
  );
}

/** The way to the questions of the last reading session, while one waits for its answer. */
function OpenQuestions({ logic }: { readonly logic: Logic }): JSX.Element | null {
  if (logic.bookmarks.shown.value?.hasOpenQuestions !== true) {
    return null;
  }
  return (
    <Button
      press={() => {
        logic.navigation.open("questions");
      }}
    >
      {messages.value.answerQuestionsAction}
    </Button>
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
      <Place logic={logic} shown={bookmarks.shown.value} />
      <OpenQuestions logic={logic} />
      {books.current.value === null ? null : <DeleteBook logic={logic} bookId={books.current.value.id} />}
    </ScreenFrame>
  );
}
