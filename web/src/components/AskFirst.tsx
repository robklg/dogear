import type { JSX } from "preact";

import { Question, type QuestionProps } from "./Question";
import { Button } from "./ui/Button";

interface AskFirstProps extends QuestionProps {
  /** What the action does. */
  readonly label: string;
  /** Whether the question stands in place of the action. */
  readonly asked: boolean;
  readonly ask: () => void;
  /** The accessible name of the action, where its label is not enough without what is around it. */
  readonly name?: string;
  /** An answer is awaited, so the action is not available. */
  readonly waiting?: boolean;
}

/** An action that cannot be undone: a text button that gives way to a warning with two answers. */
export function AskFirst({ label, name, waiting, asked, ask, ...question }: AskFirstProps): JSX.Element {
  return (
    <div class="choices">
      {asked ? (
        <Question {...question} />
      ) : (
        <Button variant="text" name={name} waiting={waiting} press={ask}>
          {label}
        </Button>
      )}
    </div>
  );
}
