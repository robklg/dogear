import { expect, test } from "vitest";

import { fakeCoreServer, fakeScheduler, fakeStorage, PASSWORD, type FakeCoreServer } from "../test/fakes";
import type { Account } from "./ports";
import { createSignIn, type SignIn } from "./sign-in";
import { createSignInForm, type SignInForm } from "./sign-in-form";

const bookworm: Account = { id: "00000000-0000-4000-8000-00000000000a", name: "bookworm", role: "reader", bookLanguages: [], tier: "navigator", goals: ["comprehension"] };

interface Device {
  readonly server: FakeCoreServer;
  readonly signIn: SignIn;
  readonly form: SignInForm;
}

function device(): Device {
  const server = fakeCoreServer([bookworm]);
  const signIn = createSignIn({ api: server, storage: fakeStorage(), scheduler: fakeScheduler() });
  return { server, signIn, form: createSignInForm(signIn) };
}

function fill(form: SignInForm, name: string, password: string): void {
  form.changeName(name);
  form.changePassword(password);
}

function values(form: SignInForm): string[] {
  return [form.name.value, form.password.value];
}

test("a confirmed sign-in signs the account in and empties the form", async () => {
  const { signIn, form } = device();
  fill(form, "bookworm", PASSWORD);

  await form.submit();

  expect(signIn.state.value).toEqual({ kind: "signedIn", account: bookworm });
  expect(values(form)).toEqual(["", ""]);
  expect(form.failure.value).toBeNull();
});

test("a rejected sign-in keeps the values and has the message of the code", async () => {
  const { form } = device();
  fill(form, "bookworm", "a wrong password");

  await form.submit();

  expect(values(form)).toEqual(["bookworm", "a wrong password"]);
  expect(form.failure.value).toBe("rejectionCredentials");
});

test("an unanswered sign-in keeps the values and asks to try again", async () => {
  const { server, form } = device();
  server.goDown();
  fill(form, "bookworm", PASSWORD);

  await form.submit();

  expect(values(form)).toEqual(["bookworm", PASSWORD]);
  expect(form.failure.value).toBe("tryAgainLater");
});

test("the message of a failure goes when the form is submitted again", async () => {
  const { server, signIn, form } = device();
  server.goDown();
  fill(form, "bookworm", PASSWORD);
  await form.submit();
  server.comeUp();
  server.pause();

  expect(form.action.value).toBe("signInAction");
  const submitted = form.submit();
  expect(form.failure.value).toBeNull();
  expect(form.sending.value).toBe(true);
  expect(form.action.value).toBe("signInWaiting");
  server.resume();
  await submitted;

  expect(form.sending.value).toBe(false);
  expect(form.action.value).toBe("signInAction");
  expect(signIn.state.value).toEqual({ kind: "signedIn", account: bookworm });
});

test("a form that is under way is not sent a second time", async () => {
  const server = fakeCoreServer([bookworm]);
  let asked = 0;
  const signIn = createSignIn({
    api: {
      ...server,
      signIn: async (credentials) => {
        asked += 1;
        return server.signIn(credentials);
      },
    },
    storage: fakeStorage(),
    scheduler: fakeScheduler(),
  });
  const form = createSignInForm(signIn);
  fill(form, "bookworm", PASSWORD);
  server.pause();

  const first = form.submit();
  const second = form.submit();
  server.resume();
  await Promise.all([first, second]);

  expect(asked).toBe(1);
});

test("a form that is cleared has no values and no message", async () => {
  const { form } = device();
  fill(form, "bookworm", "a wrong password");
  await form.submit();

  form.clear();

  expect(values(form)).toEqual(["", ""]);
  expect(form.failure.value).toBeNull();
});
