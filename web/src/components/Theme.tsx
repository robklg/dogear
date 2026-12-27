import type { JSX } from "preact";

import { labelOfTheme, type ThemeEditor } from "../logic";
import { messages } from "../messages";
import { SelectField } from "./ui/Field";
import { Alert } from "./ui/Notice";

/** The colours in which one account sees the app: those of the device, or a theme of the app. */
export function Theme({ editor }: { readonly editor: ThemeEditor }): JSX.Element {
  const text = messages.value;
  return (
    <div aria-busy={editor.pending.value}>
      <SelectField
        label={text.themeLabel}
        value={editor.chosen.value}
        options={[
          { value: "", label: text.themeDevice },
          ...editor.options.value.map((value) => ({ value, label: text[labelOfTheme(value)] })),
        ]}
        onChange={(value) => void editor.choose(value)}
      />
      <Alert message={editor.failure.value} />
    </div>
  );
}
