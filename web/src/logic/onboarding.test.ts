import { expect, test } from "vitest";

import { knownLanguage } from "../mock/language";
import {
  fakeClock,
  fakeCoreServer,
  fakeCoverPixels,
  fakeCovers,
  fakeCoverStore,
  fakeHistory,
  fakePhotoScaler,
  fakePhotoStore,
  fakeScheduler,
  fakeStorage,
  fakeUuidSource,
  PASSWORD,
  type FakeCoreServer,
  type FakeStorage,
} from "../test/fakes";
import { createLogic, type Account, type Logic } from ".";

const bookworm: Account = {
  id: "00000000-0000-4000-8000-00000000000a",
  name: "bookworm",
  role: "reader",
  bookLanguages: [],
  tier: "navigator",
  goals: [],
};
const owl: Account = { ...bookworm, id: "00000000-0000-4000-8000-00000000000d", name: "owl" };
const storyteller: Account = {
  ...bookworm,
  id: "00000000-0000-4000-8000-00000000000c",
  name: "storyteller",
  role: "parent",
};
const asBookworm = { name: bookworm.name, password: PASSWORD };

interface Device {
  readonly server: FakeCoreServer;
  /** Open the app on the device: a first visit or a restart. */
  readonly open: () => Promise<Logic>;
}

function device(accounts: readonly Account[] = [bookworm, owl], storage: FakeStorage = fakeStorage()): Device {
  const server = fakeCoreServer(accounts);
  return {
    server,
    open: async () => {
      const logic = createLogic({
        api: server,
        covers: fakeCovers,
        photos: fakePhotoScaler(),
        photoStore: fakePhotoStore(),
        coverStore: fakeCoverStore(),
        coverPixels: fakeCoverPixels(),
        storage,
        history: fakeHistory("/"),
        clock: fakeClock(),
        scheduler: fakeScheduler(),
        newId: fakeUuidSource(),
        bookLanguage: knownLanguage("en"),
        reload: () => undefined,
      });
      await logic.wake();
      return logic;
    },
  };
}

/** A device on which this account is signed in, with the app open. */
async function signedIn(account: Account = bookworm): Promise<Device & { readonly logic: Logic }> {
  const made = device([account, owl]);
  made.server.holdSignIn(account);
  return { ...made, logic: await made.open() };
}

function screenOf(logic: Logic): string {
  return logic.view.screen.value;
}

/** On to the last step, keeping each value. */
function toGoals(logic: Logic): void {
  logic.onboarding.next();
  logic.onboarding.next();
  logic.onboarding.next();
}

test("SCREEN-049 a reader without a goal gets the onboarding after a sign-in", async () => {
  const logic = await device().open();
  expect(screenOf(logic)).toBe("signIn");

  await logic.signIn.signIn(asBookworm);

  expect(screenOf(logic)).toBe("onboarding");
});

test("SCREEN-049 a reader without a goal gets it after a check of the sign-in", async () => {
  const { logic } = await signedIn();

  expect(screenOf(logic)).toBe("onboarding");
});

test.each<[string, Account]>([
  ["a reader with a goal", { ...bookworm, goals: ["vocabulary"] }],
  ["a reader with a goal that the app does not know", { ...bookworm, goals: ["spelling"] }],
  ["a parent", storyteller],
])("SCREEN-049 %s gets no onboarding", async (_case, account) => {
  const { logic } = await signedIn(account);

  expect(screenOf(logic)).toBe("books");
});

test("SCREEN-049 the steps follow the list of settings, and Back returns", async () => {
  const { logic } = await signedIn();
  const { onboarding } = logic;
  expect([onboarding.number.value, onboarding.count, onboarding.back.value]).toEqual([1, 4, null]);
  const seen = [onboarding.setting.value];

  for (let step = 0; step < 3; step += 1) {
    onboarding.next();
    seen.push(onboarding.setting.value);
  }

  expect(seen).toEqual(["appLanguage", "bookLanguages", "theme", "goals"]);
  expect(onboarding.isLast.value).toBe(true);
  expect([onboarding.actionLabel.value, onboarding.greeting.value]).toEqual(["doneAction", undefined]);
  onboarding.back.value?.();
  expect(onboarding.setting.value).toBe("theme");
});

test("SCREEN-049 Next on a kept value sends nothing", async () => {
  const { logic, server } = await signedIn();

  toGoals(logic);

  const account = await server.getAccount();
  expect(account.kind === "confirmed" ? account.data : null).toEqual(bookworm);
});

test("SCREEN-049 the primary action waits while a change is pending", async () => {
  const { logic, server } = await signedIn();
  server.pause();

  const chosen = logic.settings.appLanguage.choose("nl");
  expect(logic.onboarding.waiting.value).toBe(true);
  logic.onboarding.next();
  expect(logic.onboarding.number.value).toBe(1);
  server.resume();
  await chosen;

  expect(logic.onboarding.waiting.value).toBe(false);
});

test("SCREEN-049 Done waits for a saved goal, and a saved goal does not end the onboarding", async () => {
  const { logic, open } = await signedIn();
  toGoals(logic);
  expect(logic.onboarding.unavailable.value).toBe(true);
  logic.onboarding.next();
  expect(screenOf(logic)).toBe("onboarding");

  await logic.settings.goals.toggle("comprehension");

  expect(screenOf(logic)).toBe("onboarding");
  expect(logic.onboarding.unavailable.value).toBe(false);
  logic.onboarding.next();
  expect(screenOf(logic)).toBe("books");
  expect(screenOf(await open())).toBe("books");
});

test("SCREEN-051 there is no way out without a failure", async () => {
  const { logic } = await signedIn();

  for (let step = 0; step < 3; step += 1) {
    expect(logic.onboarding.offersLater.value).toBe(false);
    logic.onboarding.next();
  }

  expect(logic.onboarding.offersLater.value).toBe(false);
});

test("SCREEN-051 after a choice that is not saved, the reader finishes later", async () => {
  const { logic, server, open } = await signedIn();
  toGoals(logic);
  server.goDown();
  await logic.settings.goals.toggle("comprehension");
  expect(logic.onboarding.offersLater.value).toBe(true);
  server.comeUp();

  logic.onboarding.finishLater();

  expect(screenOf(logic)).toBe("books");
  await logic.wake();
  expect(screenOf(logic)).toBe("books");
  expect(screenOf(await open())).toBe("onboarding");
});

test("SCREEN-051 the next sign-in on the same page shows the onboarding again, at its first step", async () => {
  const { logic, server } = await signedIn();
  toGoals(logic);
  server.goDown();
  await logic.settings.goals.toggle("comprehension");
  server.comeUp();
  logic.onboarding.finishLater();

  await logic.signOut.signOut();
  await logic.signIn.signIn(asBookworm);

  expect(screenOf(logic)).toBe("onboarding");
  expect(logic.onboarding.number.value).toBe(1);
  expect(logic.onboarding.offersLater.value).toBe(false);
});

test("SCREEN-051 a failure with a saved goal offers no way out but Done", async () => {
  const { logic } = await signedIn();
  toGoals(logic);
  await logic.settings.goals.toggle("comprehension");

  // Taking the only goal away is refused.
  await logic.settings.goals.toggle("comprehension");

  expect(logic.settings.goals.failure.value).toBe("rejectionGoalsEmpty");
  expect(logic.onboarding.offersLater.value).toBe(false);
  expect(logic.onboarding.unavailable.value).toBe(false);
});

test("the check of the same account by another tab keeps the step", async () => {
  const { logic, server } = await signedIn();
  logic.onboarding.next();
  server.pause();

  const checked = logic.signIn.reload();
  expect(screenOf(logic)).toBe("onboarding");
  server.resume();
  await checked;

  expect(logic.onboarding.number.value).toBe(2);
});

test("another account starts at its own first step", async () => {
  const { logic } = await signedIn();
  logic.onboarding.next();

  await logic.signIn.signIn({ name: owl.name, password: PASSWORD });

  expect(screenOf(logic)).toBe("onboarding");
  expect(logic.onboarding.number.value).toBe(1);
});
