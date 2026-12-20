import { computed, signal, type ReadonlySignal } from "@preact/signals";

import type { MessageKey } from "../messages";
import { failureMessage } from "./message-keys";
import type { SignIn } from "./sign-in";

// The functions are properties, so a component can pass one on as a handler.
export interface SignInForm {
  readonly name: ReadonlySignal<string>;
  readonly password: ReadonlySignal<string>;
  /** Whether a sign-in waits for its answer. */
  readonly sending: ReadonlySignal<boolean>;
  /** What the button of the form says: what it does, or that a sign-in is under way. */
  readonly action: ReadonlySignal<MessageKey>;
  /** Why the last sign-in did not succeed, or null. */
  readonly failure: ReadonlySignal<MessageKey | null>;
  readonly changeName: (name: string) => void;
  readonly changePassword: (password: string) => void;
  /** Forget the values and the message: the readers of a household share a device. */
  readonly clear: () => void;
  /** Sign in with the values of the form. A failure leaves the values for the next try. */
  readonly submit: () => Promise<void>;
}

export function createSignInForm(signIn: Pick<SignIn, "signIn">): SignInForm {
  const name = signal("");
  const password = signal("");
  const sending = signal(false);
  const failure = signal<MessageKey | null>(null);

  function clear(): void {
    name.value = "";
    password.value = "";
    failure.value = null;
  }

  async function submit(): Promise<void> {
    if (sending.value) {
      return;
    }
    sending.value = true;
    failure.value = null;
    const answer = await signIn.signIn({ name: name.value, password: password.value });
    sending.value = false;
    failure.value = failureMessage(answer);
    if (answer.kind === "confirmed") {
      clear();
    }
  }

  return {
    name,
    password,
    sending,
    action: computed(() => (sending.value ? "signInWaiting" : "signInAction")),
    failure,
    changeName: (value) => {
      name.value = value;
    },
    changePassword: (value) => {
      password.value = value;
    },
    clear,
    submit,
  };
}
