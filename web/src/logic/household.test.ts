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
import { createLogic, type Account, type Logic } from ".";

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
const child: Account = {
  id: "00000000-0000-4000-8000-00000000000a",
  name: "Bookworm",
  role: "reader",
  bookLanguages: [],
  tier: "navigator",
  goals: ["comprehension"],
};

interface Device {
  readonly server: FakeCoreServer;
  readonly logic: Logic;
  readonly history: FakeHistory;
}

/** The app open on the path, before it has asked the core server anything. */
function open(server: FakeCoreServer, path: string, storage = fakeStorage()): Device {
  const history = fakeHistory(path);
  const logic = createLogic({
    api: server,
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
  return { server, logic, history };
}

/** A household of a parent and a reader, with the app open on the path, after the sign-in of the named account. */
async function openAs(account: Account, path: string): Promise<Device> {
  const device = open(fakeCoreServer([parent, child]), path);
  await device.logic.signIn.signIn({ name: account.name, password: PASSWORD });
  await settled();
  return device;
}

test("SCREEN-028 the household screen asks for the accounts only once the sign-in is confirmed", async () => {
  const server = fakeCoreServer([parent, child]);
  let asked = 0;
  const counting: FakeCoreServer = {
    ...server,
    listAccounts: async () => {
      asked += 1;
      return server.listAccounts();
    },
  };
  const storage = fakeStorage();
  storage.setItem("dogear.account", JSON.stringify(parent));
  server.holdSignIn(parent);
  server.goDown();
  const { logic } = open(counting, "/household", storage);
  expect(logic.view.screen.value).toBe("household");
  expect(logic.household.notice.value).toBe("householdLoading");

  await logic.wake();
  expect(logic.household.notice.value).toBe("householdUnreachable");
  expect(asked).toBe(0);

  server.comeUp();
  await logic.wake();
  await settled();
  expect(asked).toBe(1);
  expect(logic.household.members.value).toHaveLength(2);
  expect(logic.household.notice.value).toBeNull();
});

test("SCREEN-015 the household screen loads the accounts, ordered by name, when a parent opens it", async () => {
  const { logic } = await openAs(parent, "/household");
  await settled();

  expect(logic.view.screen.value).toBe("household");
  expect(logic.household.members.value.map((member) => [member.name, member.role])).toEqual([
    ["Bookworm", "reader"],
    ["Storyteller", "parent"],
  ]);
  expect(logic.household.notice.value).toBeNull();
});

test("SCREEN-014 a reader without book languages starts from their own app language, not that of the parent", async () => {
  const { logic } = await openAs(parent, "/household");
  await settled();
  const member = logic.household.members.value.find((other) => other.id === child.id);

  await member?.appLanguage.choose("en");
  expect(member?.editor.languages.value).toEqual([english]);
  await member?.editor.add(german);

  expect(member?.editor.languages.value).toEqual([english, german]);
});

test("the household screen is the child of the account screen", async () => {
  const { history } = await openAs(parent, "/household");

  expect(history.entries().map((entry) => entry.path)).toEqual(["/", "/account", "/household"]);
});

test("SCREEN-015 a reader who opens the household path lands on the account screen and asks for nothing", async () => {
  const { logic, server } = await openAs(child, "/household");
  await settled();

  expect(logic.view.screen.value).toBe("account");
  expect(logic.view.isParent.value).toBe(false);
  expect(logic.household.members.value).toEqual([]);
  expect(await server.listAccounts()).toEqual({ kind: "rejected", code: "not_a_parent" });
});

test("SCREEN-015 a parent who edits the list of a reader sends the ID of that reader", async () => {
  const { logic, server } = await openAs(parent, "/household");
  await settled();
  const member = logic.household.members.value.find((other) => other.id === child.id);

  await member?.editor.add(german);

  expect(member?.editor.languages.value).toEqual([dutch, german]);
  const answer = await server.listAccounts();
  expect(answer.kind === "confirmed" ? answer.data.find((account) => account.id === child.id)?.bookLanguages : null).toEqual([
    dutch,
    german,
  ]);
  expect(logic.books.form.languages.value).toEqual([english]);
});

test("SCREEN-015 a parent who edits their own list there changes the languages of the add-book form", async () => {
  const { logic } = await openAs(parent, "/household");
  await settled();
  const own = logic.household.members.value.find((other) => other.id === parent.id);

  await own?.editor.add(german);

  expect(logic.books.form.languages.value).toEqual([english, german]);
  expect(logic.bookLanguages.languages.value).toEqual([english, german]);
});

test("an outage while the accounts are listed is told", async () => {
  const { logic, server } = await openAs(parent, "/household");
  await settled();
  server.goDown();

  await logic.household.load();

  expect(logic.household.notice.value).toBe("householdUnreachable");
  expect(logic.household.members.value).toEqual([]);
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
