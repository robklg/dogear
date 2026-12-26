import type { JSX } from "preact";

import type { TierEditor } from "../logic";
import { fill, messages } from "../messages";
import { DateField, SelectField } from "./ui/Field";
import { Alert } from "./ui/Notice";

/** The birth date of a reader, the tier that follows from it, and whether a summary can be asked at that tier. */
export function TierSettings({ editor }: { readonly editor: TierEditor }): JSX.Element {
  const text = messages.value;
  const choices = editor.choices.value;
  return (
    <div aria-busy={editor.pending.value}>
      <DateField
        label={text.birthDateLabel}
        value={editor.birthDate.value}
        onChange={(value) => void editor.setBirthDate(value)}
      />
      {choices.length === 0 ? null : (
        <SelectField
          label={text.tierLabel}
          value={editor.chosen.value}
          options={choices.map(({ value, name }) => ({
            value,
            label: value === "" ? fill(text.tierByAge, { tier: text[name] }) : text[name],
          }))}
          onChange={(value) => void editor.choose(value)}
        />
      )}
      <p class="hint">
        {editor.canAskSummary.value
          ? fill(text.tierAsksSummary, { goal: text.skillComprehension })
          : text.tierAsksNoSummary}
      </p>
      <Alert message={editor.failure.value} />
    </div>
  );
}
