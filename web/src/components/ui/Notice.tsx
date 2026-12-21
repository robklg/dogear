// Live regions. Each stays in the page while it is empty, so that assistive
// technology announces the text that appears in it.
import type { JSX } from "preact";
import { useId } from "preact/hooks";

import { fill, messages, type MessageKey } from "../../messages";
import { Button } from "./Button";

interface NoticeProps {
  readonly message: MessageKey | null;
  /** The values of the placeholders of the message. */
  readonly values?: Readonly<Record<string, string>>;
}

function textOf({ message, values = {} }: NoticeProps): string {
  return message === null ? "" : fill(messages.value[message], values);
}

/** News that can wait until the person has finished what they are doing. */
export function Status(props: NoticeProps): JSX.Element {
  return (
    <p role="status" class="notice">
      {textOf(props)}
    </p>
  );
}

/** A failure that the person has to know about now. */
export function Alert(props: NoticeProps): JSX.Element {
  return (
    <p role="alert" class="notice alert">
      {textOf(props)}
    </p>
  );
}

interface AlertToDismissProps {
  readonly message: MessageKey;
  readonly dismiss: () => void;
}

/** A failure that stays until the person dismisses it. */
export function AlertToDismiss({ message, dismiss }: AlertToDismissProps): JSX.Element {
  const text = messages.value;
  const id = useId();
  return (
    <div class="notice alert">
      <p id={id} role="alert">
        {text[message]}
      </p>
      <Button describedBy={id} press={dismiss}>
        {text.dismissAction}
      </Button>
    </div>
  );
}
