import type { JSX } from "preact";

import { languageCodeOf, languageName, type Logic } from "../logic";
import { fill, locale, messages } from "../messages";
import { Button } from "./ui/Button";
import { Cover } from "./ui/Cover";
import { SelectField, TextField } from "./ui/Field";
import { Alert, Status } from "./ui/Notice";
import { ScreenFrame } from "./ui/ScreenFrame";

export function CheckBookScreen({ logic }: { readonly logic: Logic }): JSX.Element {
  const text = messages.value;
  const { form } = logic.books;
  const coverUrl = form.coverUrl.value;
  return (
    <ScreenFrame
      title={text.addBookTitle}
      back={logic.navigation.back}
      primary={{
        label: text[form.action.value],
        act: () => void form.submit(),
        waiting: form.sending.value,
        sendsFields: true,
      }}
    >
      <Status message={form.success.value} />
      <TextField
        label={text.bookTitle}
        autocomplete="off"
        value={form.title.value}
        onChange={form.changeTitle}
      />
      <TextField label={text.bookAuthor} autocomplete="off" value={form.author.value} onChange={form.changeAuthor} />
      <SelectField
        label={text.bookLanguage}
        value={form.language.value}
        options={form.languages.value.map((code) => ({ value: code, label: languageName(code, locale.value) }))}
        onChange={(value) => {
          const code = languageCodeOf(value);
          if (code !== null) {
            form.changeLanguage(code);
          }
        }}
      />
      <TextField
        label={text.bookPageCount}
        inputmode="numeric"
        autocomplete="off"
        value={form.pageCount.value}
        onChange={form.changePageCount}
      />
      {form.pageCountChoices.value.length === 0 ? null : (
        <div role="group" aria-labelledby="page-count-choices" class="row">
          <p id="page-count-choices" class="hint">
            {text.pageCountChoices}
          </p>
          {form.pageCountChoices.value.map((count) => (
            <Button
              key={count}
              name={fill(text.usePageCount, { count: String(count) })}
              press={() => {
                form.choosePageCount(count);
              }}
            >
              {count}
            </Button>
          ))}
        </div>
      )}
      {coverUrl === null ? null : (
        <div class="row">
          <Cover url={coverUrl} description={text.chosenCover} />
          <Button variant="text" press={form.leaveOutCover}>
            {text.leaveOutCoverAction}
          </Button>
        </div>
      )}
      <Alert message={form.failure.value} />
    </ScreenFrame>
  );
}
