import type { JSX } from "preact";

import type { Logic } from "../logic";
import { messages } from "../messages";
import { AskFirst } from "./AskFirst";
import { Status } from "./ui/Notice";

/** The way to delete a book, after a warning that says what is lost with it. */
export function DeleteBook({ logic, bookId }: { readonly logic: Logic; readonly bookId: string }): JSX.Element {
  const text = messages.value;
  const { deletion } = logic;
  const failure = deletion.failure.value;
  return (
    <div>
      <AskFirst
        label={text.deleteBookAction}
        asked={deletion.asked.value === bookId}
        ask={() => {
          deletion.ask(bookId);
        }}
        warning={text[deletion.question.value]}
        confirmLabel={text.deleteBookConfirm}
        cancelLabel={text.deleteBookCancel}
        confirm={() => void deletion.confirm()}
        cancel={deletion.cancel}
      />
      <Status message={failure?.bookId === bookId ? failure.message : null} />
    </div>
  );
}
