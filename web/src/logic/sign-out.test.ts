import { expect, test } from "vitest";

import { fakeCoreServer, fakeScheduler, fakeStorage, PASSWORD, type FakeCoreServer } from "../test/fakes";
import type { Account } from "./ports";
import { createSignIn, type SignIn } from "./sign-in";
import { createSignOut, type SignOut } from "./sign-out";

const bookworm: Account = { id: "00000000-0000-4000-8000-00000000000a", name: "bookworm", role: "reader" };
const asBookworm = { name: bookworm.name, password: PASSWORD };

interface Device {
  readonly server: FakeCoreServer;
  readonly signIn: SignIn;
  readonly signOut: SignOut;
}

async function deviceOfBookworm(): Promise<Device> {
  const server = fakeCoreServer([bookworm]);
  const signIn = createSignIn({ api: server, storage: fakeStorage(), scheduler: fakeScheduler() });
  const signOut = createSignOut(signIn);
  await signIn.signIn(asBookworm);
  return { server, signIn, signOut };
}

test("the name is that of the account whose sign-in the core server confirmed", async () => {
  const { signIn, signOut } = await deviceOfBookworm();
  expect(signOut.accountName.value).toBe("bookworm");

  await signIn.signOut();

  expect(signOut.accountName.value).toBeNull();
});

test("a confirmed sign-out signs the account out", async () => {
  const { signIn, signOut } = await deviceOfBookworm();

  await signOut.signOut();

  expect(signIn.state.value).toEqual({ kind: "signedOut" });
  expect(signOut.failure.value).toBeNull();
});

test("an unanswered sign-out leaves the account signed in and asks to try again", async () => {
  const { server, signIn, signOut } = await deviceOfBookworm();
  server.goDown();

  await signOut.signOut();

  expect(signIn.state.value).toEqual({ kind: "signedIn", account: bookworm });
  expect(signOut.failure.value).toBe("signOutFailed");
});

test("the message of a failed sign-out goes when the sign-in ends", async () => {
  const { server, signIn, signOut } = await deviceOfBookworm();
  server.goDown();
  await signOut.signOut();
  server.comeUp();

  signIn.expire();
  await signIn.signIn(asBookworm);

  expect(signOut.failure.value).toBeNull();
});
