import type { JSX } from "preact";

import { around, messages, type MessageKey } from "../../messages";
import { Digits } from "./Figure";
import { Statistics } from "./Statistics";

interface Sentence {
  readonly message: MessageKey;
  readonly values: Readonly<Record<string, string>>;
}

interface ScoreProps {
  /** The sentence that tells the score, its parts and the note on them, or null. */
  readonly score: {
    readonly line: Sentence;
    readonly parts: readonly { readonly key: string; readonly value: string; readonly name: MessageKey }[];
    readonly note: MessageKey | null;
  } | null;
}

function Told({ line }: { readonly line: Sentence }): JSX.Element {
  // The sentence that nothing was earned has no number.
  if (line.message === "scoreNone") {
    return <>{messages.value[line.message]}</>;
  }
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

/** Each part of the score, and the note on the limit of the day. */
function Parts({ score }: { readonly score: NonNullable<ScoreProps["score"]> }): JSX.Element {
  return (
    <>
      {score.parts.length === 0 ? null : <Statistics statistics={score.parts} />}
      {score.note === null ? null : <p class="hint">{messages.value[score.note]}</p>}
    </>
  );
}

/**
 * The score of a reading session: the sentence that tells it, with its figure
 * set apart, then each part. The live region stays in the page while there is
 * no score, and holds the sentence alone, so that it is announced once.
 */
export function Score({ score }: ScoreProps): JSX.Element {
  return (
    <div class="score">
      <p role="status">{score === null ? null : <Told line={score.line} />}</p>
      {score === null ? null : <Parts score={score} />}
    </div>
  );
}
