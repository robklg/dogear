import type { JSX } from "preact";

import type { TierEditor } from "../logic";
import { fill, messages } from "../messages";
import { DateField, SelectField } from "./ui/Field";
import { Alert } from "./ui/Notice";

/** The birth date of a reader, their tier, and what that tier means for a summary. */
export function TierSettings({ editor }: { readonly editor: TierEditor }): JSX.Element {
  const text = messages.value;
  return (
    <div aria-busy={editor.pending.value}>
      <DateField
        label={text.birthDateLabel}
        value={editor.birthDate.value}
        onChange={(value) => void editor.setBirthDate(value)}
      />
      <SelectField
        label={text.tierLabel}
        value={editor.chosen.value}
        options={editor.choices.value.map(({ value, name, byAge }) => ({
          value,
          label: byAge ? fill(text.tierByAge, { tier: text[name] }) : text[name],
        }))}
        onChange={(value) => void editor.choose(value)}
      />
      <p class="hint">{fill(text[editor.hint.value], { goal: text.skillComprehension })}</p>
      <Alert message={editor.failure.value} />
    </div>
  );
}
