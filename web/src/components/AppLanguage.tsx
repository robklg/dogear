import type { JSX } from "preact";

import { appLanguageChoices, type AppLanguageEditor } from "../logic";
import { messages } from "../messages";
import { SelectField } from "./ui/Field";
import { Alert } from "./ui/Notice";

/** The language of the app of one account: that of the device, or one of the languages of the app. */
export function AppLanguage({ editor }: { readonly editor: AppLanguageEditor }): JSX.Element {
  const text = messages.value;
  return (
    <div aria-busy={editor.pending.value}>
      <SelectField
        label={text.appLanguageLabel}
        value={editor.chosen.value}
        options={[
          { value: "", label: text.appLanguageDevice },
          ...appLanguageChoices.map(({ value, name }) => ({ value, label: name })),
        ]}
        onChange={(value) => void editor.choose(value)}
      />
      <Alert message={editor.failure.value} />
    </div>
  );
}
