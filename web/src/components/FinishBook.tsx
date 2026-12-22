import type { JSX } from "preact";
import { useLayoutEffect, useRef } from "preact/hooks";

import type { Logic } from "../logic";
import { messages } from "../messages";
import { Button } from "./ui/Button";
import { focusScreenHeading } from "./ui/ScreenFrame";

/** The question takes the focus, because the button that asked it leaves the page. */
function Question(): JSX.Element {
  const question = useRef<HTMLParagraphElement>(null);
  useLayoutEffect(() => {
    question.current?.focus();
  }, []);
  return (
    <p ref={question} tabIndex={-1}>
      {messages.value.finishBookQuestion}
    </p>
  );
}

/** The way for a reader to say that they read a book to the end, after a question whether they mean it. */
export function FinishBook({ logic, bookId }: { readonly logic: Logic; readonly bookId: string }): JSX.Element {
  const text = messages.value;
  const { progress } = logic;
  if (progress.finished.value === bookId) {
    return <></>;
  }
  // The answers leave the page with the question, and the focus would fall to the body.
  function answer(give: () => void): () => void {
    return () => {
      give();
      focusScreenHeading();
    };
  }
  return (
    <div class="finish-book">
      {progress.asked.value === bookId ? (
        <>
          <Question />
          <Button press={answer(progress.confirm)}>{text.finishBookConfirm}</Button>
          <Button variant="text" press={answer(progress.cancel)}>
            {text.finishBookCancel}
          </Button>
        </>
      ) : (
        <Button
          variant="text"
          press={() => {
            progress.ask(bookId);
          }}
        >
          {text.finishBookAction}
        </Button>
      )}
    </div>
  );
}
