import type { JSX } from "preact";
import { useLayoutEffect, useRef } from "preact/hooks";

import type { Logic } from "../logic";
import { messages } from "../messages";
import { Button } from "./ui/Button";
import { Status } from "./ui/Notice";
import { focusScreenHeading } from "./ui/ScreenFrame";

/** The warning takes the focus, because the button that asked leaves the page. */
function Warning({ text }: { readonly text: string }): JSX.Element {
  const warning = useRef<HTMLParagraphElement>(null);
  useLayoutEffect(() => {
    warning.current?.focus();
  }, []);
  return (
    <p ref={warning} tabIndex={-1}>
      {text}
    </p>
  );
}

/** The way to delete a book, after a warning that says what is lost with it. */
export function DeleteBook({ logic, bookId }: { readonly logic: Logic; readonly bookId: string }): JSX.Element {
  const text = messages.value;
  const { deletion } = logic;
  const failure = deletion.failure.value;
  return (
    <div class="finish-book">
      {deletion.asked.value === bookId ? (
        <>
          <Warning text={text[deletion.question.value]} />
          <Button
            press={() => {
              void deletion.confirm();
              focusScreenHeading();
            }}
          >
            {text.deleteBookConfirm}
          </Button>
          <Button
            variant="text"
            press={() => {
              deletion.cancel();
              focusScreenHeading();
            }}
          >
            {text.deleteBookCancel}
          </Button>
        </>
      ) : (
        <Button
          variant="text"
          press={() => {
            deletion.ask(bookId);
          }}
        >
          {text.deleteBookAction}
        </Button>
      )}
      <Status message={failure?.bookId === bookId ? failure.message : null} />
    </div>
  );
}
