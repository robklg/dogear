import type { JSX } from "preact";

import type { Logic } from "../logic";
import { fill, messages } from "../messages";
import { changeScreen } from "../motion";
import { AskFirst } from "./AskFirst";
import { Button } from "./ui/Button";

/**
 * The way for a reader to say that they read a book to the end, after a question
 * whether they mean it. A finished book has none, nor has a book of another account (SCREEN-044).
 */
export function FinishBook({ logic, bookId }: { readonly logic: Logic; readonly bookId: string }): JSX.Element | null {
  const text = messages.value;
  const { progress } = logic;
  const { message, values } = progress.question.value;
  return logic.finishedBooks.isFinished(bookId) || logic.books.belongsTo(bookId) !== null ? null : (
    <AskFirst
      label={text.finishBookAction}
      asked={progress.asked.value === bookId}
      ask={() => {
        progress.ask(bookId);
      }}
      warning={fill(text[message], values)}
      confirmLabel={text.finishBookConfirm}
      cancelLabel={text.finishBookCancel}
      // The cover moves to its place on the celebration.
      confirm={() => {
        changeScreen(progress.confirm);
      }}
      cancel={progress.cancel}
    />
  );
}

/** That a book is finished, with the way to its celebration (SCREEN-090). */
export function FinishedNote({ open }: { readonly open: () => void }): JSX.Element {
  const text = messages.value;
  return (
    <div class="finished-note">
      <p>{text.finishedNote}</p>
      <Button
        press={() => {
          changeScreen(open);
        }}
      >
        {text.celebrationAction}
      </Button>
    </div>
  );
}
