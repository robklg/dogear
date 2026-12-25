import type { JSX } from "preact";

import { around, messages, type MessageKey } from "../../messages";
import { Digits } from "./Figure";

interface ScoreProps {
  /** The sentence that tells the stars or points, with their number, or null. */
  readonly line: { readonly message: MessageKey; readonly values: Readonly<Record<string, string>> } | null;
}

function Told({ line }: { readonly line: NonNullable<ScoreProps["line"]> }): JSX.Element {
  const { before, after } = around(messages.value[line.message], "count");
  return (
    <>
      {before}
      <span class="figure">
        <Digits value={line.values["count"] ?? ""} />
      </span>
      {after}
    </>
  );
}

/**
 * The score of a reading session: the sentence that tells it, with its figure
 * set apart. The live region stays in the page while there is no score.
 */
export function Score({ line }: ScoreProps): JSX.Element {
  return (
    <div class="score">
      <p role="status">{line === null ? null : <Told line={line} />}</p>
    </div>
  );
}
