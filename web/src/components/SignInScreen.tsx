import type { JSX } from "preact";

import type { Logic } from "../logic";
import { messages } from "../messages";
import { TextField } from "./ui/Field";
import { Alert } from "./ui/Notice";
import { ScreenFrame } from "./ui/ScreenFrame";

export function SignInScreen({ logic }: { readonly logic: Logic }): JSX.Element {
  const text = messages.value;
  const form = logic.signInForm;
  return (
    <ScreenFrame
      title={text.signInTitle}
      primary={{
        label: text[form.action.value],
        act: () => void form.submit(),
        waiting: form.sending.value,
        sendsFields: true,
      }}
    >
      <TextField
        label={text.accountName}
        autocomplete="username"
        autocapitalize="none"
        spellcheck={false}
        value={form.name.value}
        onChange={form.changeName}
      />
      <TextField
        label={text.password}
        secret
        autocomplete="current-password"
        value={form.password.value}
        onChange={form.changePassword}
      />
      <Alert message={form.failure.value} />
    </ScreenFrame>
  );
}
