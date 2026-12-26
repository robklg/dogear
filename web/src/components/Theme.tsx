import type { JSX } from "preact";

import { themes, type ThemeEditor } from "../logic";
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
          ...themes.map(({ value, label }) => ({ value, label: text[label] })),
        ]}
        onChange={(value) => void editor.choose(value)}
      />
      <Alert message={editor.failure.value} />
    </div>
  );
}
