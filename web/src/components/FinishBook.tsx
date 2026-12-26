import type { JSX } from "preact";

import type { Logic } from "../logic";
import { fill, messages } from "../messages";
import { AskFirst } from "./AskFirst";

/** The way for a reader to say that they read a book to the end, after a question whether they mean it. */
export function FinishBook({ logic, bookId }: { readonly logic: Logic; readonly bookId: string }): JSX.Element | null {
  const text = messages.value;
  const { progress } = logic;
  const { message, values } = progress.question.value;
  return progress.finished.value === bookId ? null : (
    <AskFirst
      label={text.finishBookAction}
      asked={progress.asked.value === bookId}
      ask={() => {
        progress.ask(bookId);
      }}
      warning={fill(text[message], values)}
      confirmLabel={text.finishBookConfirm}
      cancelLabel={text.finishBookCancel}
      confirm={progress.confirm}
      cancel={progress.cancel}
    />
  );
}
