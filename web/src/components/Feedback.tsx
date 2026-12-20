// Live regions. Each stays in the page while it is empty, so that assistive
// technology announces the text that appears in it.
import type { JSX } from "preact";

import { fill, messages, type MessageKey } from "../messages";

interface FeedbackProps {
  readonly message: MessageKey | null;
  /** The values of the placeholders of the message. */
  readonly values?: Readonly<Record<string, string>>;
}

function textOf({ message, values = {} }: FeedbackProps): string {
  return message === null ? "" : fill(messages.value[message], values);
}

/** News that can wait until the person has finished what they are doing. */
export function Status(props: FeedbackProps): JSX.Element {
  return <p role="status">{textOf(props)}</p>;
}

/** A failure that the person has to know about now. */
export function Alert(props: FeedbackProps): JSX.Element {
  return <p role="alert">{textOf(props)}</p>;
}
