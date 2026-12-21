import type { JSX } from "preact";

import { around, messages, type MessageKey } from "../../messages";
import { Digits } from "./Figure";

interface ScoreProps {
  /** What to say about the assessment, or null. The region stays in the page while it says nothing. */
  readonly message: MessageKey | null;
  /** The score as a reader reads it. Empty until the assessment arrived. */
  readonly score: string;
}

function Told({ message, score }: { readonly message: MessageKey; readonly score: string }): JSX.Element {
  const { before, after } = around(messages.value[message], "score");
  return (
    <>
      {before}
      {score === "" ? null : (
        <span class="figure">
          <Digits value={score} />
        </span>
      )}
      {after}
    </>
  );
}

/**
 * The score of the assessment, the centre of the screen of a submitted
 * reading session: the sentence that tells it, with its figure set apart,
 * and a line filled to it. The live region is the notice of the assessment.
 */
export function Score({ message, score }: ScoreProps): JSX.Element {
  return (
    <div class="score">
      <p role="status">{message === null ? null : <Told message={message} score={score} />}</p>
      <span class="line" aria-hidden="true">
        <span class="fill" style={{ width: `${score === "" ? "0" : score}%` }} />
      </span>
    </div>
  );
}
