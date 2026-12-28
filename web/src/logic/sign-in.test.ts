import { expect, test } from "vitest";

import {
  fakeCoreServer,
  fakeScheduler,
  fakeStorage,
  PASSWORD,
  settled,
  type FakeCoreServer,
  type FakeScheduler,
  type FakeStorage,
} from "../test/fakes";
import { knownLanguage } from "../mock/language";
import { takeFaults } from "./faults";
import { roles, type Account, type AccountApi, type Answer } from "./ports";
import { createSignIn, type SignIn } from "./sign-in";

const bookworm: Account = { id: "00000000-0000-4000-8000-00000000000a", name: "bookworm", role: "reader", bookLanguages: [], tier: "navigator", goals: [] };
const storyteller: Account = {
  id: "00000000-0000-4000-8000-00000000000c",
  name: "storyteller",
  role: "parent",
  bookLanguages: [],
  tier: "navigator",
  goals: [],
};
const asBookworm = { name: bookworm.name, password: PASSWORD };
const asStoryteller = { name: storyteller.name, password: PASSWORD };

interface Device {
  readonly server: FakeCoreServer;
  readonly storage: FakeStorage;
  readonly scheduler: FakeScheduler;
  readonly signIn: SignIn;
  /** The browser app after a reload: the same storage and core server. */
  readonly restarted: () => SignIn;
}

function device(api?: (server: FakeCoreServer) => AccountApi): Device {
  const server = fakeCoreServer([bookworm, storyteller]);
  const storage = fakeStorage();
  const scheduler = fakeScheduler();
  const create = (): SignIn => createSignIn({ api: api?.(server) ?? server, storage, scheduler });
  return { server, storage, scheduler, signIn: create(), restarted: create };
}

test("the state is unknown until the core server has answered", () => {
  const { signIn } = device();

  expect(signIn.state.value).toEqual({ kind: "unknown", lastAccount: null });
});

test("a check finds the account whose sign-in the browser holds", async () => {
  const { server, signIn } = device();
  server.holdSignIn(bookworm);

  await signIn.check();

  expect(signIn.state.value).toEqual({ kind: "signedIn", account: bookworm });
});

test("the device keeps the tier of an account, and never a birth date", async () => {
  const { server, storage, signIn, restarted } = device();
  const ofParent = { birthDate: "2018-03-14", givenTier: "explorer", tierByAge: "starter" } as const;
  // A parent is told their own account with these, so one of a parent holds them here.
  const account: Account = { ...storyteller, id: "00000000-0000-4000-8000-00000000000d", tier: "explorer" };
  server.holdSignIn({ ...account, ...ofParent });

  await signIn.check();

  expect(storage.getItem("dogear.account")).not.toContain("2018");
  expect(restarted().state.value).toEqual({ kind: "unknown", lastAccount: account });
});

test("the device keeps the goals and the theme of an account", async () => {
  const { server, signIn, restarted } = device();
  // The core server of the test holds bookworm without them, so this is an account of its own.
  const id = "00000000-0000-4000-8000-00000000000e";
  const account: Account = { ...bookworm, id, goals: ["vocabulary"], theme: "dark" };
  server.holdSignIn(account);

  await signIn.check();

  expect(restarted().state.value).toEqual({ kind: "unknown", lastAccount: account });
});

test("SCREEN-094 the device keeps for how many days photos are kept, also through a change of a setting", async () => {
  const { server, signIn, restarted } = device();
  // The core server of the test holds bookworm without it, so this is an account of its own.
  const account: Account = { ...bookworm, id: "00000000-0000-4000-8000-00000000000f", photosKeptDays: 7 };
  server.holdSignIn(account);
  await signIn.check();

  signIn.accountChanged({ ...bookworm, id: account.id, theme: "dark" }, "theme");

  expect(restarted().state.value).toEqual({ kind: "unknown", lastAccount: { ...account, theme: "dark" } });
});

test("SCREEN-094 the device forgets the number once the core server leaves it out", async () => {
  const { server, storage, signIn, restarted } = device();
  storage.setItem("dogear.account", JSON.stringify({ ...bookworm, photosKeptDays: 7 }));
  server.holdSignIn(bookworm);

  await signIn.check();

  expect(restarted().state.value).toEqual({ kind: "unknown", lastAccount: bookworm });
});

test.each([0, -1, 7.5, "7", null])("SCREEN-094 a stored number of days of %j is left out, and the account stays", (days) => {
  const { storage, restarted } = device();
  storage.setItem("dogear.account", JSON.stringify({ ...bookworm, photosKeptDays: days }));

  expect(restarted().state.value).toEqual({ kind: "unknown", lastAccount: bookworm });
  expect(takeFaults()).toEqual([]);
});

test("an account that an earlier version stored has no goals, and is no fault", () => {
  const { storage, restarted } = device();
  const { id, name, role, bookLanguages, tier } = bookworm;
  storage.setItem("dogear.account", JSON.stringify({ id, name, role, bookLanguages, tier }));

  expect(restarted().state.value).toEqual({ kind: "unknown", lastAccount: bookworm });
  expect(takeFaults()).toEqual([]);
});

test("a stored theme and skill that the app does not know leave the account readable", () => {
  const { storage, restarted } = device();
  const account = { ...bookworm, goals: ["spelling"], theme: "sepia" };
  storage.setItem("dogear.account", JSON.stringify(account));

  expect(restarted().state.value).toEqual({ kind: "unknown", lastAccount: account });
  expect(takeFaults()).toEqual([]);
});

test("the answer to one change of a setting undoes no other", async () => {
  const { signIn } = device();
  await signIn.signIn(asBookworm);
  const dutch = knownLanguage("nl");

  // Each answer holds the account as the core server read it, before the other changes.
  signIn.accountChanged({ ...bookworm, goals: ["vocabulary"] }, "goals");
  signIn.accountChanged({ ...bookworm, theme: "dark" }, "theme");
  signIn.accountChanged({ ...bookworm, appLanguage: dutch }, "appLanguage");
  signIn.accountChanged({ ...bookworm, bookLanguages: [dutch] }, "bookLanguages");

  const account = { ...bookworm, goals: ["vocabulary"], theme: "dark", appLanguage: dutch, bookLanguages: [dutch] };
  expect(signIn.state.value).toEqual({ kind: "signedIn", account });
  signIn.accountChanged(bookworm, "theme");
  expect(signIn.state.value).toEqual({ kind: "signedIn", account: { ...account, theme: undefined } });
});

test("an account that an earlier version stored counts as one of the highest tier", () => {
  const { storage, restarted } = device();
  const { id, name, role, bookLanguages } = bookworm;
  storage.setItem("dogear.account", JSON.stringify({ id, name, role, bookLanguages }));

  expect(restarted().state.value).toEqual({ kind: "unknown", lastAccount: bookworm });
});

test("a check finds that no account is signed in", async () => {
  const { signIn } = device();

  await signIn.check();

  expect(signIn.state.value).toEqual({ kind: "signedOut" });
});

test("a check is repeated until the core server answers", async () => {
  const { server, scheduler, signIn } = device();
  server.holdSignIn(bookworm);
  server.goDown();

  await signIn.check();
  expect(signIn.state.value).toEqual({ kind: "unknown", lastAccount: null });
  expect(scheduler.delays()).toEqual([1_000]);

  scheduler.runNext();
  await settled();
  expect(scheduler.delays()).toEqual([2_000]);

  server.comeUp();
  scheduler.runNext();
  await settled();
  expect(signIn.state.value).toEqual({ kind: "signedIn", account: bookworm });
  expect(scheduler.delays()).toEqual([]);
});

test.each([
  ["an account is signed in", bookworm, { kind: "signedIn", account: bookworm }],
  ["no account is signed in", null, { kind: "signedOut" }],
])("the retry of a check is dropped once the core server says that %s", async (_name, held, state) => {
  const { server, scheduler, signIn } = device();
  if (held !== null) {
    server.holdSignIn(held);
  }
  server.goDown();
  await signIn.check();
  expect(scheduler.delays()).toEqual([1_000]);

  server.comeUp();
  await signIn.check();

  expect(signIn.state.value).toEqual(state);
  expect(scheduler.delays()).toEqual([]);
});

test("a sign-in with the right credentials signs the account in", async () => {
  const { signIn } = device();
  await signIn.check();

  const answer = await signIn.signIn(asBookworm);

  expect(answer).toEqual({ kind: "confirmed", data: bookworm });
  expect(signIn.state.value).toEqual({ kind: "signedIn", account: bookworm });
});

test("a sign-in with wrong credentials gives the code and leaves the account signed out", async () => {
  const { signIn } = device();
  await signIn.check();

  const answer = await signIn.signIn({ name: bookworm.name, password: "wrong" });

  expect(answer).toEqual({ kind: "rejected", code: "credentials_rejected" });
  expect(signIn.state.value).toEqual({ kind: "signedOut" });
});

test("a sign-in that the core server does not answer leaves the account signed out", async () => {
  const { server, signIn } = device();
  await signIn.check();
  server.goDown();

  const answer = await signIn.signIn(asBookworm);

  expect(answer).toEqual({ kind: "unreachable" });
  expect(signIn.state.value).toEqual({ kind: "signedOut" });
});

test("the browser app remembers the account that signed in on this device", async () => {
  const { server, signIn, restarted } = device();
  await signIn.signIn(asBookworm);
  server.goDown();

  expect(restarted().state.value).toEqual({ kind: "unknown", lastAccount: bookworm });
});

test.each(roles)("the browser app reads a stored account with the role %s", (role) => {
  const { storage, restarted } = device();
  storage.setItem("dogear.account", JSON.stringify({ ...bookworm, role }));

  expect(restarted().state.value).toEqual({ kind: "unknown", lastAccount: { ...bookworm, role } });
});

test("FAULT-001 a stored account that cannot be read is absent and a fault", () => {
  const { storage, restarted } = device();
  storage.setItem("dogear.account", '{"id": 5');

  expect(restarted().state.value).toEqual({ kind: "unknown", lastAccount: null });
  expect(takeFaults()).toEqual([{ kind: "unreadableStoredValue", value: "account" }]);
});

test("FAULT-001 a stored account of another shape is absent and a fault", () => {
  const { storage, restarted } = device();
  storage.setItem("dogear.account", JSON.stringify({ ...bookworm, role: "visitor" }));

  expect(restarted().state.value).toEqual({ kind: "unknown", lastAccount: null });
  expect(takeFaults()).toEqual([{ kind: "unreadableStoredValue", value: "account" }]);
});

test("a sign-out signs the account out and forgets it", async () => {
  const { signIn, restarted } = device();
  await signIn.signIn(asBookworm);

  const answer = await signIn.signOut();

  expect(answer.kind).toBe("confirmed");
  expect(signIn.state.value).toEqual({ kind: "signedOut" });
  expect(restarted().state.value).toEqual({ kind: "unknown", lastAccount: null });
});

test("a sign-out that the core server does not answer leaves the account signed in", async () => {
  const { server, signIn } = device();
  await signIn.signIn(asBookworm);
  server.goDown();

  const answer = await signIn.signOut();

  expect(answer).toEqual({ kind: "unreachable" });
  expect(signIn.state.value).toEqual({ kind: "signedIn", account: bookworm });
});

test("a sign-in that ended signs the account out and forgets it", async () => {
  const { signIn, restarted } = device();
  await signIn.signIn(asBookworm);

  signIn.expire();

  expect(signIn.state.value).toEqual({ kind: "signedOut" });
  expect(restarted().state.value).toEqual({ kind: "unknown", lastAccount: null });
});

test("while another account signs in, no account counts as signed in", async () => {
  const { server, signIn } = device();
  await signIn.signIn(asBookworm);
  server.pause();

  const signingIn = signIn.signIn(asStoryteller);
  expect(signIn.state.value).toEqual({ kind: "unknown", lastAccount: bookworm });

  server.resume();
  await signingIn;
  expect(signIn.state.value).toEqual({ kind: "signedIn", account: storyteller });
});

test("a refused sign-in of another account leaves the first account signed in", async () => {
  const { signIn } = device();
  await signIn.signIn(asBookworm);

  const answer = await signIn.signIn({ name: storyteller.name, password: "wrong" });
  await settled();

  expect(answer).toEqual({ kind: "rejected", code: "credentials_rejected" });
  expect(signIn.state.value).toEqual({ kind: "signedIn", account: bookworm });
});

test("an unanswered sign-in of another account is followed by a check", async () => {
  const { server, scheduler, signIn } = device();
  await signIn.signIn(asBookworm);
  server.goDown();

  await signIn.signIn(asStoryteller);
  await settled();
  expect(signIn.state.value).toEqual({ kind: "unknown", lastAccount: bookworm });
  expect(scheduler.delays()).toEqual([1_000]);

  server.comeUp();
  scheduler.runNext();
  await settled();
  expect(signIn.state.value).toEqual({ kind: "signedIn", account: bookworm });
});

test("SCREEN-033 the answer to one change of the account undoes no other change", async () => {
  const { signIn } = device();
  await signIn.signIn(asBookworm);
  const dutch = knownLanguage("nl");

  // Each answer holds the account as the core server read it, before the other change.
  signIn.accountChanged({ ...bookworm, appLanguage: dutch }, "appLanguage");
  signIn.accountChanged({ ...bookworm, bookLanguages: [dutch] }, "bookLanguages");

  expect(signIn.state.value).toEqual({
    kind: "signedIn",
    account: { ...bookworm, appLanguage: dutch, bookLanguages: [dutch] },
  });
});

test("a check that left before a confirmed change is not applied, and is asked once more", async () => {
  const { signIn, checks } = deviceWithHeldChecks();
  await signIn.signIn(asBookworm);
  const changed: Account = { ...bookworm, goals: ["comprehension"], theme: "dark" };

  const checking = signIn.check();
  signIn.accountChanged(changed, "goals");
  signIn.accountChanged(changed, "theme");
  // The core server read the account before the changes.
  checks[0]?.({ kind: "confirmed", data: bookworm });
  await checking;

  expect(signIn.state.value).toEqual({ kind: "signedIn", account: changed });
  expect(checks).toHaveLength(2);

  const later: Account = { ...changed, tier: "explorer" };
  checks[1]?.({ kind: "confirmed", data: later });
  await settled();
  expect(signIn.state.value).toEqual({ kind: "signedIn", account: later });
  expect(checks).toHaveLength(2);
});

test("after a sign-in in another tab no account counts as signed in until the core server answers", async () => {
  const { server, signIn, restarted } = device();
  await signIn.signIn(asBookworm);
  const otherTab = restarted();
  await otherTab.signIn(asStoryteller);
  server.pause();

  const reloading = signIn.reload();
  expect(signIn.state.value).toEqual({ kind: "unknown", lastAccount: storyteller });

  server.resume();
  await reloading;
  expect(signIn.state.value).toEqual({ kind: "signedIn", account: storyteller });
});

/** A device whose checks wait until the test answers them, oldest first. */
function deviceWithHeldChecks(): Device & { readonly checks: ((answer: Answer<Account>) => void)[] } {
  const checks: ((answer: Answer<Account>) => void)[] = [];
  const made = device((server) => ({
    signIn: async (credentials) => server.signIn(credentials),
    signOut: async () => server.signOut(),
    listAccounts: async () => server.listAccounts(),
    setBookLanguages: async (accountId, bookLanguages) => server.setBookLanguages(accountId, bookLanguages),
    setTier: async (accountId, settings) => server.setTier(accountId, settings),
    setAppLanguage: async (accountId, appLanguage) => server.setAppLanguage(accountId, appLanguage),
    setGoals: async (goals) => server.setGoals(goals),
    setTheme: async (theme) => server.setTheme(theme),
    getAccount: async () =>
      new Promise((resolve) => {
        checks.push(resolve);
      }),
  }));
  return { ...made, checks };
}

test("a sign-in that is asked for during a check is applied after it", async () => {
  const { signIn, checks } = deviceWithHeldChecks();

  const checking = signIn.check();
  const signingIn = signIn.signIn(asBookworm);
  checks[0]?.({ kind: "notSignedIn" });
  await checking;
  await signingIn;

  expect(signIn.state.value).toEqual({ kind: "signedIn", account: bookworm });
});

test("a check that is asked for during a sign-in leaves after it", async () => {
  const { server, signIn } = device();
  await signIn.signIn(asBookworm);
  server.pause();

  const signingIn = signIn.signIn(asStoryteller);
  const checking = signIn.check();
  server.resume();
  await signingIn;
  await checking;

  expect(signIn.state.value).toEqual({ kind: "signedIn", account: storyteller });
});

test("a check that is asked for during a sign-out leaves after it", async () => {
  const { server, signIn } = device();
  await signIn.signIn(asBookworm);
  server.pause();

  const signingOut = signIn.signOut();
  const checking = signIn.check();
  server.resume();
  await signingOut;
  await checking;

  expect(signIn.state.value).toEqual({ kind: "signedOut" });
});

test("a check that is asked for while another one waits is asked once", async () => {
  const { server, signIn, checks } = deviceWithHeldChecks();
  server.pause();

  const signingIn = signIn.signIn(asBookworm);
  const checking = signIn.check();
  const checkingAgain = signIn.check();
  server.resume();
  await signingIn;
  expect(checks).toHaveLength(1);

  checks[0]?.({ kind: "confirmed", data: bookworm });
  await checking;
  await checkingAgain;
  expect(checks).toHaveLength(1);
});

test("a check that is asked for while another one is under way leaves after it", async () => {
  const { signIn, checks } = deviceWithHeldChecks();

  const first = signIn.check();
  const second = signIn.check();
  expect(checks).toHaveLength(1);
  checks[0]?.({ kind: "notSignedIn" });
  await first;
  expect(checks).toHaveLength(2);

  checks[1]?.({ kind: "confirmed", data: bookworm });
  await second;
  expect(signIn.state.value).toEqual({ kind: "signedIn", account: bookworm });

  void signIn.check();
  expect(checks).toHaveLength(3);
});

test("a sign-in that ended during the sign-in of another account does not undo that sign-in", async () => {
  const { server, signIn } = device();
  await signIn.signIn(asBookworm);
  server.pause();

  const signingIn = signIn.signIn(asStoryteller);
  signIn.expire();
  server.resume();
  await signingIn;
  await settled();

  expect(signIn.state.value).toEqual({ kind: "signedIn", account: storyteller });
});

test("a sign-in that ended during a check is checked again after it", async () => {
  const { signIn, checks } = deviceWithHeldChecks();
  await signIn.signIn(asBookworm);

  const checking = signIn.check();
  signIn.expire();
  expect(signIn.state.value).toEqual({ kind: "signedOut" });
  checks[0]?.({ kind: "confirmed", data: bookworm });
  await checking;
  expect(checks).toHaveLength(2);

  checks[1]?.({ kind: "notSignedIn" });
  await settled();
  expect(signIn.state.value).toEqual({ kind: "signedOut" });
});

test("a sign-in that ended while no request is under way asks the core server nothing", async () => {
  const { signIn, checks } = deviceWithHeldChecks();
  await signIn.signIn(asBookworm);

  signIn.expire();

  expect(signIn.state.value).toEqual({ kind: "signedOut" });
  expect(checks).toHaveLength(0);
});

test("an answer that left before another tab changed the sign-in does not count", async () => {
  const { storage, signIn, checks } = deviceWithHeldChecks();
  await signIn.signIn(asBookworm);
  const checking = signIn.check();

  storage.setItem("dogear.account", JSON.stringify(storyteller));
  const reloading = signIn.reload();
  checks[0]?.({ kind: "confirmed", data: bookworm });
  await checking;
  expect(signIn.state.value).toEqual({ kind: "unknown", lastAccount: storyteller });

  checks[1]?.({ kind: "confirmed", data: storyteller });
  await reloading;
  expect(signIn.state.value).toEqual({ kind: "signedIn", account: storyteller });
});

test("a retry of a check that waits is not asked again by an unanswered sign-out", async () => {
  const { server, scheduler, signIn } = device();
  server.goDown();
  await signIn.check();

  await signIn.signOut();

  expect(scheduler.delays()).toEqual([1_000]);
});

test("a check without an answer is known as unanswered until the core server answers", async () => {
  const { server, scheduler, signIn } = device();
  server.goDown();
  expect(signIn.unanswered.value).toBe(false);

  await signIn.check();
  expect(signIn.unanswered.value).toBe(true);

  server.comeUp();
  scheduler.runNext();
  await settled();
  expect(signIn.unanswered.value).toBe(false);
});
