import type { JSX } from "preact";
import { useLayoutEffect, useRef } from "preact/hooks";

import { Button } from "./ui/Button";
import { focusScreenHeading } from "./ui/ScreenFrame";

export interface QuestionProps {
  /** What the reader loses. */
  readonly warning: string;
  readonly confirmLabel: string;
  readonly cancelLabel: string;
  readonly confirm: () => void;
  readonly cancel: () => void;
}

/** A warning and its two answers. It takes the focus, because the button that asked for it leaves the page. */
export function Question({ warning, confirmLabel, cancelLabel, confirm, cancel }: QuestionProps): JSX.Element {
  const question = useRef<HTMLParagraphElement>(null);
  useLayoutEffect(() => {
    question.current?.focus();
  }, []);
  // The answers leave the page with the warning, and the focus would fall to the body.
  function answer(give: () => void): () => void {
    return () => {
      give();
      focusScreenHeading();
    };
  }
  return (
    <>
      <p ref={question} tabIndex={-1}>
        {warning}
      </p>
      <Button press={answer(confirm)}>{confirmLabel}</Button>
      <Button variant="text" press={answer(cancel)}>
        {cancelLabel}
      </Button>
    </>
  );
}
