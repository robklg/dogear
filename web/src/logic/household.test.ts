import { expect, test } from "vitest";

import { knownLanguage } from "../mock/language";
import {
  fakeClock,
  fakeCoreServer,
  fakeCoverPixels, fakeCovers, fakeCoverStore, fakePhotoScaler, fakePhotoStore,
  fakeHistory,
  fakeScheduler,
  fakeStorage,
  fakeUuidSource,
  PASSWORD,
  settled,
  type FakeCoreServer,
  type FakeHistory,
} from "../test/fakes";
import { createLogic, type Account, type Logic, type ReaderMember } from ".";

const dutch = knownLanguage("nl");
const english = knownLanguage("en");
const german = knownLanguage("de");

const parent: Account = {
  id: "00000000-0000-4000-8000-00000000000c",
  name: "Storyteller",
  role: "parent",
  bookLanguages: [english],
  tier: "navigator",
  goals: [],
};
const otherParent: Account = { ...parent, id: "00000000-0000-4000-8000-00000000000d", name: "Teller" };
const child: Account = {
  id: "00000000-0000-4000-8000-00000000000a",
  name: "Bookworm",
  role: "reader",
  bookLanguages: [],
  tier: "navigator",
  goals: ["comprehension"],
};

const readerPaths = ["/household/reader", "/household/reader/settings"] as const;
const paths = ["/household", ...readerPaths] as const;

interface Device {
  readonly server: FakeCoreServer;
  readonly logic: Logic;
  readonly history: FakeHistory;
  /** How often the accounts were asked for. */
  readonly asked: () => number;
}

type Storage = ReturnType<typeof fakeStorage>;

/** A storage that holds the choice of an account, as an earlier visit left it. */
function withChoice(readerId: string, account: Account = parent, storage: Storage = fakeStorage()): Storage {
  storage.setItem(`dogear.chosenReader.${account.id}`, JSON.stringify({ readerId }));
  return storage;
}

/** The app open on the path, before it has asked the core server anything. */
function open(server: FakeCoreServer, path: string, storage: Storage = fakeStorage()): Device {
  let asked = 0;
  const history = fakeHistory(path);
  const counting: FakeCoreServer = {
    ...server,
    listAccounts: async () => {
      asked += 1;
      return server.listAccounts();
    },
  };
  const logic = createLogic({
    api: counting,
    covers: fakeCovers,
    photos: fakePhotoScaler(),
    photoStore: fakePhotoStore(),
    coverStore: fakeCoverStore(),
    coverPixels: fakeCoverPixels(),
    storage,
    history,
    clock: fakeClock(),
    scheduler: fakeScheduler(),
    newId: fakeUuidSource(),
    bookLanguage: dutch,
    reload: () => undefined,
  });
  history.onMove(logic.navigation.follow);
  return { server, logic, history, asked: () => asked };
}

function household(): FakeCoreServer {
  return fakeCoreServer([parent, child, otherParent]);
}

/** The app open on the path of a household, after the sign-in of the named account. */
async function openAs(account: Account, path: string, storage: Storage = fakeStorage()): Promise<Device> {
  const device = open(household(), path, storage);
  await device.logic.signIn.signIn({ name: account.name, password: PASSWORD });
  await settled();
  return device;
}

function pathsOf(history: FakeHistory): string[] {
  return history.entries().slice(0, history.current() + 1).map((entry) => entry.path);
}

function readerOf(logic: Logic): ReaderMember {
  const reader = logic.household.reader.value;
  if (reader === null) {
    throw new Error("No reader is chosen.");
  }
  return reader;
}

test("SCREEN-015 the accounts are asked for only once the sign-in is confirmed", async () => {
  const server = household();
  const storage = fakeStorage();
  storage.setItem("dogear.account", JSON.stringify(parent));
  server.holdSignIn(parent);
  server.goDown();
  const { logic, asked } = open(server, "/household", storage);
  expect(logic.view.screen.value).toBe("household");
  expect(logic.household.notice.value).toBe("householdLoading");

  await logic.wake();
  expect(logic.household.notice.value).toBe("householdUnreachable");
  expect(asked()).toBe(0);

  server.comeUp();
  await logic.wake();
  await settled();
  expect(asked()).toBe(1);
  expect(logic.household.members.value).toHaveLength(3);
  expect(logic.household.notice.value).toBeNull();
});

test("SCREEN-015 every account is listed by name and role, and of a parent nothing else is held", async () => {
  const { logic } = await openAs(parent, "/household");

  expect(logic.view.screen.value).toBe("household");
  expect(logic.household.members.value.map((member) => [member.name, member.role])).toEqual([
    ["Bookworm", "reader"],
    ["Storyteller", "parent"],
    ["Teller", "parent"],
  ]);
  const parents = logic.household.members.value.filter((member) => member.role === "parent");
  expect(parents.map((member) => Object.keys(member).sort())).toEqual([
    ["id", "name", "role"],
    ["id", "name", "role"],
  ]);
  expect(logic.household.notice.value).toBeNull();
});

test("SCREEN-015 a reader is opened as a new entry, and Back leads to the household and then to the books", async () => {
  const { logic, history, asked } = await openAs(parent, "/household");

  logic.household.choose(child.id);

  expect(logic.view.screen.value).toBe("householdReader");
  expect(readerOf(logic).name).toBe("Bookworm");
  expect(pathsOf(history)).toEqual(["/", "/household", "/household/reader"]);

  logic.navigation.open("readerSettings");
  expect(logic.view.screen.value).toBe("readerSettings");
  // The accounts are asked for on entering the household, not on moving within it.
  expect(asked()).toBe(1);

  for (const screen of ["householdReader", "household", "books"] as const) {
    logic.navigation.back();
    await history.moved();
    expect(logic.view.screen.value).toBe(screen);
  }
});

test.each(readerPaths)("SCREEN-015 %s says that the accounts are on their way", (path) => {
  const storage = withChoice(child.id);
  storage.setItem("dogear.account", JSON.stringify(parent));
  const server = household();
  server.holdSignIn(parent);
  const { logic } = open(server, path, storage);

  expect(logic.view.screen.value).toBe(path === "/household/reader" ? "householdReader" : "readerSettings");
  expect(logic.household.notice.value).toBe("householdLoading");
});

test.each(readerPaths)("SCREEN-015 a reload on %s keeps the reader", async (path) => {
  const storage = fakeStorage();
  const first = await openAs(parent, "/household", storage);
  first.logic.household.choose(child.id);

  const { logic } = await openAs(parent, path, storage);

  expect(logic.view.screen.value).toBe(path === "/household/reader" ? "householdReader" : "readerSettings");
  expect(readerOf(logic).name).toBe("Bookworm");
});

test.each(
  readerPaths.flatMap((path) =>
    (
      [
        ["no stored choice", null],
        ["an unknown one", "00000000-0000-4000-8000-0000000000ff"],
        ["that of a parent", otherParent.id],
      ] as const
    ).map(([name, readerId]) => [path, name, readerId] as const),
  ),
)("SCREEN-015 %s with %s shows the household screen, and the history follows", async (path, _name, readerId) => {
  const { logic, history } = await openAs(parent, path, readerId === null ? fakeStorage() : withChoice(readerId));
  await settled();

  expect(logic.view.screen.value).toBe("household");
  expect(logic.navigation.route.value).toBe("household");
  expect(pathsOf(history)).toEqual(["/", "/household"]);
});

test("SCREEN-015 two parents on one device each keep their own choice, as an identifier only", async () => {
  const storage = withChoice(child.id, parent);
  const { logic } = await openAs(otherParent, "/household/reader", storage);
  await settled();
  expect(logic.view.screen.value).toBe("household");

  const first = await openAs(parent, "/household/reader", storage);
  expect(first.logic.view.screen.value).toBe("householdReader");
  expect(storage.getItem(`dogear.chosenReader.${parent.id}`)).not.toContain("Bookworm");
  expect(storage.getItem(`dogear.chosenReader.${otherParent.id}`)).toBeNull();
});

test.each(paths)("SCREEN-015 a reader on %s sees the books screen and asks for no accounts", async (path) => {
  const { logic, history, asked, server } = await openAs(child, path);
  await settled();
  await history.moved();
  await settled();

  expect(logic.view.screen.value).toBe("books");
  expect(logic.books.empty.value).toBe(true);
  expect(pathsOf(history)).toEqual(["/"]);
  expect(logic.view.isParent.value).toBe(false);
  expect(asked()).toBe(0);
  expect(await server.listAccounts()).toEqual({ kind: "rejected", code: "not_a_parent" });
});

test.each(paths)("SCREEN-015 an outage is told on %s", async (path) => {
  const { logic, server } = await openAs(parent, path, withChoice(child.id));
  server.goDown();

  await logic.household.load();

  expect(logic.view.screen.value).toBe(path === "/household" ? "household" : logic.navigation.route.value);
  expect(logic.household.notice.value).toBe("householdUnreachable");
  expect(logic.household.members.value).toEqual([]);
  expect(logic.household.reader.value).toBeNull();
});

test.each(paths)("SCREEN-015 the sign-in screen shows where the accounts answer not signed in on %s", async (path) => {
  const { logic, server } = await openAs(parent, path, withChoice(child.id));
  server.endSignIn();

  await logic.household.load();
  await settled();

  expect(logic.view.screen.value).toBe("signIn");
});

test.each(readerPaths)("SCREEN-015 signed out on %s, the path stays and the parent lands on it", async (path) => {
  const { logic, history } = open(household(), path, withChoice(child.id));
  await logic.wake();
  await settled();
  expect(logic.view.screen.value).toBe("signIn");
  expect(history.entry().path).toBe(path);

  await logic.signIn.signIn({ name: parent.name, password: PASSWORD });
  await settled();

  expect(history.entry().path).toBe(path);
  expect(readerOf(logic).name).toBe("Bookworm");
});

test.each(readerPaths)(
  "SCREEN-015 %s stays while the first check of the sign-in gets no answer and the device holds no account",
  async (path) => {
    const server = household();
    server.holdSignIn(parent);
    server.goDown();
    const { logic, history } = open(server, path, withChoice(child.id));
    await logic.wake();
    await settled();
    expect(logic.view.screen.value).toBe("checkingSignIn");
    expect(history.entry().path).toBe(path);

    server.comeUp();
    await logic.wake();
    await settled();

    expect(history.entry().path).toBe(path);
    expect(readerOf(logic).name).toBe("Bookworm");
  },
);

test.each(readerPaths)(
  "SCREEN-015 %s stays while the last account is a reader, until a parent is confirmed",
  async (path) => {
    const server = household();
    const storage = withChoice(child.id);
    storage.setItem("dogear.account", JSON.stringify(child));
    server.holdSignIn(parent);
    server.goDown();
    const { logic, history } = open(server, path, storage);
    await logic.wake();
    await settled();
    await history.moved();
    expect(logic.view.screen.value).toBe("books");
    expect(history.entry().path).toBe(path);

    server.comeUp();
    await logic.wake();
    await settled();

    expect(history.entry().path).toBe(path);
    expect(readerOf(logic).name).toBe("Bookworm");
  },
);

test.each(readerPaths)("SCREEN-015 out of reach, %s of the last parent says so and keeps its path", async (path) => {
  const server = household();
  const storage = withChoice(child.id);
  storage.setItem("dogear.account", JSON.stringify(parent));
  server.holdSignIn(parent);
  server.goDown();
  const { logic, history } = open(server, path, storage);
  await logic.wake();
  await settled();

  expect(logic.view.screen.value).toBe(path === "/household/reader" ? "householdReader" : "readerSettings");
  expect(logic.household.notice.value).toBe("householdUnreachable");
  expect(history.entry().path).toBe(path);
});

test.each(readerPaths)("SCREEN-015 the sign-in that expires on %s keeps the path, but not for a reader", async (path) => {
  const { logic, history, server } = await openAs(parent, path, withChoice(child.id));
  server.endSignIn();
  logic.signIn.expire();
  await settled();
  expect(logic.view.screen.value).toBe("signIn");
  expect(history.entry().path).toBe(path);

  await logic.signIn.signIn({ name: child.name, password: PASSWORD });
  await settled();
  await history.moved();
  await settled();

  expect(logic.view.screen.value).toBe("books");
  expect(pathsOf(history)).toEqual(["/"]);
});

/** The settings screen of the reader, opened by a parent. */
async function openSettings(account: Account = child): Promise<Device> {
  const device = open(fakeCoreServer([parent, account, otherParent]), "/household/reader/settings", withChoice(account.id));
  await device.logic.signIn.signIn({ name: parent.name, password: PASSWORD });
  await settled();
  return device;
}

test("SCREEN-099 the languages of a reader show as text", async () => {
  const { logic } = await openSettings();
  const reader = readerOf(logic);

  expect(reader.appLanguageText.value).toBe("Same as this device");
  expect(reader.bookLanguageNames.value).toEqual(["Dutch"]);

  await reader.appLanguage.choose("en");
  await reader.editor.add(german);
  await settled();

  expect(reader.appLanguageText.value).toBe("English");
  expect(reader.bookLanguageNames.value).toEqual(["English", "German"]);
});

test("SCREEN-099 editing is turned on and off by one action", async () => {
  const { logic } = await openSettings();
  expect(logic.household.editing.value).toBe(false);
  expect(logic.household.editAction.value).toBe("readerSettingsEdit");

  logic.household.toggleEditing();
  expect(logic.household.editing.value).toBe(true);
  expect(logic.household.editAction.value).toBe("doneAction");

  logic.household.toggleEditing();
  expect(logic.household.editing.value).toBe(false);
});

test("SCREEN-099 leaving the settings screen ends the editing and clears the failures", async () => {
  const { logic, history, server } = await openSettings();
  const reader = readerOf(logic);
  logic.household.toggleEditing();
  server.goDown();
  await reader.editor.add(german);
  await reader.appLanguage.choose("en");
  await reader.tier.setBirthDate("2018-01-01");
  expect(reader.editor.failure.value).not.toBeNull();

  logic.navigation.back();
  await history.moved();

  expect(logic.household.editing.value).toBe(false);
  expect(reader.editor.failure.value).toBeNull();
  expect(reader.appLanguage.failure.value).toBeNull();
  expect(reader.tier.failure.value).toBeNull();
});

test("SCREEN-099 choosing another reader ends the editing and clears the failures", async () => {
  const sibling: Account = { ...child, id: "00000000-0000-4000-8000-00000000000b", name: "Alice" };
  const server = fakeCoreServer([parent, child, sibling]);
  const { logic } = open(server, "/household/reader/settings", withChoice(child.id));
  await logic.signIn.signIn({ name: parent.name, password: PASSWORD });
  await settled();
  const reader = readerOf(logic);
  logic.household.toggleEditing();
  server.goDown();
  await reader.editor.add(german);

  logic.household.choose(sibling.id);

  expect(logic.household.editing.value).toBe(false);
  expect(reader.editor.failure.value).toBeNull();
});

test("SCREEN-015 SCREEN-034 a change for a reader is sent with their identifier, and the parent's stay", async () => {
  const { logic, server } = await openSettings();

  await readerOf(logic).editor.add(german);

  const answer = await server.listAccounts();
  const accounts = answer.kind === "confirmed" ? answer.data : [];
  expect(accounts.find((account) => account.id === child.id)?.bookLanguages).toEqual([dutch, german]);
  expect(accounts.find((account) => account.id === parent.id)?.bookLanguages).toEqual([english]);
  expect(logic.books.form.languages.value).toEqual([english]);
  expect(logic.bookLanguages.languages.value).toEqual([english]);
});

test("SCREEN-014 while the account has no book languages, the form offers the language of the app", async () => {
  const { logic } = await openAs(child, "/");

  expect(logic.books.form.languages.value).toEqual([dutch]);
  expect(logic.books.form.language.value).toBe(dutch);
});

test("SCREEN-013 the form offers the book languages of the account and starts at the first", async () => {
  const { logic } = await openAs(parent, "/");
  await logic.bookLanguages.add(german);
  await settled();

  expect(logic.books.form.languages.value).toEqual([english, german]);
  expect(logic.books.form.language.value).toBe(english);
});

test("SCREEN-013 the language of a candidate outside the list is offered for that book only", async () => {
  const { logic } = await openAs(parent, "/");
  await settled();
  const { form } = logic.books;
  const spanish = knownLanguage("es");

  form.fillFrom({ title: "El zorro", language: spanish, authors: [], otherPageCounts: [] });
  expect(form.language.value).toBe(spanish);
  expect(form.languages.value).toEqual([english, spanish]);

  form.fillFrom({ title: "The Fox", language: english, authors: [], otherPageCounts: [] });
  expect(form.language.value).toBe(english);
  expect(form.languages.value).toEqual([english]);
});
