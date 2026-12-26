import type { JSX } from "preact";
import { useId } from "preact/hooks";

import { skills, type GoalsEditor } from "../logic";
import { messages } from "../messages";
import { CheckField } from "./ui/Field";
import { Alert } from "./ui/Notice";

/** The goals of one account: each skill, to choose or to leave. */
export function Goals({ editor }: { readonly editor: GoalsEditor }): JSX.Element {
  const text = messages.value;
  const hintId = useId();
  return (
    <fieldset aria-describedby={hintId} aria-busy={editor.pending.value}>
      <legend>{text.goalsLabel}</legend>
      <p id={hintId} class="hint">
        {text.goalsHint}
      </p>
      {skills.map(({ value, label }) => (
        <CheckField
          key={value}
          label={text[label]}
          checked={editor.chosen.value.includes(value)}
          onToggle={() => void editor.toggle(value)}
        />
      ))}
      <Alert message={editor.failure.value} />
    </fieldset>
  );
}
