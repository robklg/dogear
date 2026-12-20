import type { JSX } from "preact";

import type { Logic } from "../logic";
import { messages } from "../messages";
import { Alert } from "./Feedback";
import { SCREEN_TITLE_ID, ScreenFrame } from "./ScreenFrame";

export function SignInScreen({ logic }: { readonly logic: Logic }): JSX.Element {
  const text = messages.value;
  const form = logic.signInForm;
  return (
    <ScreenFrame title={text.signInTitle}>
      <form
        aria-labelledby={SCREEN_TITLE_ID}
        onSubmit={(event) => {
          event.preventDefault();
          void form.submit();
        }}
      >
        <label for="sign-in-name">{text.accountName}</label>
        <input
          id="sign-in-name"
          type="text"
          autocomplete="username"
          autocapitalize="none"
          spellcheck={false}
          value={form.name.value}
          onInput={(event) => {
            form.changeName(event.currentTarget.value);
          }}
        />
        <label for="sign-in-password">{text.password}</label>
        <input
          id="sign-in-password"
          type="password"
          autocomplete="current-password"
          value={form.password.value}
          onInput={(event) => {
            form.changePassword(event.currentTarget.value);
          }}
        />
        <button type="submit" aria-disabled={form.sending.value}>
          {text[form.action.value]}
        </button>
        <Alert message={form.failure.value} />
      </form>
    </ScreenFrame>
  );
}
