import { screen, waitFor } from "@testing-library/preact";
import { expect, test } from "vitest";

import {
  device,
  deviceOfBookworm,
  enter,
  follow,
  heading,
  press,
  said,
  signInAsBookworm,
  submitIsHandled,
  valueOf,
} from "../test/app";
import { PASSWORD } from "../test/fakes";

async function signInForm(): Promise<ReturnType<typeof device>> {
  const made = device();
  await made.open();
  await heading("Sign in");
  return made;
}

test("the sign-in form tells a password manager which field holds what", async () => {
  await signInForm();

  expect(screen.getByLabelText<HTMLInputElement>("Name").autocomplete).toBe("username");
  expect(screen.getByLabelText<HTMLInputElement>("Password").autocomplete).toBe("current-password");
  expect(screen.getByLabelText<HTMLInputElement>("Password").type).toBe("password");
});

test("a reader who signs in sees the books", async () => {
  await signInForm();

  signInAsBookworm();

  expect(await heading("Books")).toBeDefined();
});

test("a wrong password is told, and the reader stays on the form", async () => {
  await signInForm();
  enter("Name", "Bookworm");
  enter("Password", "a wrong password");

  press("Sign in");

  await waitFor(() => {
    expect(said().alerts).toEqual(["That name or password is not right. Try again."]);
  });
  expect(await heading("Sign in")).toBeDefined();
});

test("SCREEN-005 a sign-in that the core server does not answer stays in the form, with a message", async () => {
  const { server } = await signInForm();
  server.goDown();

  signInAsBookworm();

  await waitFor(() => {
    expect(said().alerts).toEqual(["The app cannot reach its server. Wait a moment and try again."]);
  });
  expect([valueOf("Name"), valueOf("Password")]).toEqual(["Bookworm", PASSWORD]);

  server.comeUp();
  press("Sign in");
  expect(await heading("Books")).toBeDefined();
});

test("a form that waits for its answer says so on its button, and that the button is not available", async () => {
  const { server } = await signInForm();
  expect(screen.getByRole("button", { name: "Sign in" }).getAttribute("aria-disabled")).toBe("false");
  server.pause();

  signInAsBookworm();

  await waitFor(() => {
    expect(screen.getByRole("button", { name: "Signing in…" }).getAttribute("aria-disabled")).toBe("true");
  });
  server.resume();
  expect(await heading("Books")).toBeDefined();
});

test("SCREEN-001 the focus stays in the field in which a reader types", async () => {
  await signInForm();
  const name = screen.getByLabelText("Name");
  name.focus();

  enter("Name", "Book");
  await waitFor(() => {
    expect(valueOf("Name")).toBe("Book");
  });
  enter("Name", "Bookworm");
  await waitFor(() => {
    expect(valueOf("Name")).toBe("Bookworm");
  });

  expect(document.activeElement).toBe(name);
});

test("the app handles the sign-in form, so the browser does not send it and load the page again", async () => {
  await signInForm();

  expect(submitIsHandled("Sign in")).toBe(true);
});

test("a reader who signs out sees an empty sign-in form", async () => {
  await signInForm();
  signInAsBookworm();
  await heading("Books");

  follow("Your account");
  await heading("Your account");
  press("Sign out");

  await heading("Sign in");
  expect([valueOf("Name"), valueOf("Password")]).toEqual(["", ""]);
});

test("a sign-out that the core server does not answer is told, and the reader stays signed in", async () => {
  const { server } = await deviceOfBookworm();
  follow("Your account");
  await heading("Your account");
  server.goDown();

  press("Sign out");

  await waitFor(() => {
    expect(said().alerts).toEqual(["Signing out did not work. Wait a moment and try again."]);
  });
  expect(await heading("Your account")).toBeDefined();
});
