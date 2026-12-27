import { beforeEach, describe, expect, test, vi } from "vitest";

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
  settled,
} from "../test/fakes";
import { takeFaults } from "./faults";
import type { OfferedTheme } from "./ports";
import { createLogic, type Account } from ".";

const bookworm: Account = {
  id: "00000000-0000-4000-8000-00000000000a",
  name: "bookworm",
  role: "reader",
  bookLanguages: [],
  tier: "navigator",
  goals: ["comprehension"],
};
const storyteller: Account = { ...bookworm, id: "00000000-0000-4000-8000-00000000000c", name: "storyteller" };
const key = `dogear.themes.${bookworm.id}`;

beforeEach(() => {
  takeFaults();
});

function device(points = 0, account: Account = bookworm) {
  const server = fakeCoreServer([account, storyteller]);
  server.holdSignIn(account);
  if (points > 0) {
    server.givePoints(account, points);
  }
  const asked = vi.spyOn(server, "listThemes");
  const bought = vi.spyOn(server, "buyTheme");
  const storage = fakeStorage();
  const photoStore = fakePhotoStore();
  const clock = fakeClock();
  const newId = fakeUuidSource();
  return {
    server,
    asked,
    bought,
    storage,
    open: async () => {
      const scheduler = fakeScheduler();
      const history = fakeHistory("/");
      const logic = createLogic({
        api: server,
        covers: fakeCovers,
        coverPixels: fakeCoverPixels(),
        photos: fakePhotoScaler(),
        photoStore,
        coverStore: fakeCoverStore(),
        storage,
        history,
        clock,
        scheduler,
        newId,
        bookLanguage: knownLanguage("en"),
        reload: () => undefined,
      });
      history.onMove(logic.navigation.follow);
      await logic.wake();
      await settled();
      return {
        logic,
        history,
        /** Go to the themes screen and let the answer arrive. */
        show: async () => {
          logic.navigation.open("themes");
          await settled();
        },
      };
    },
  };
}

type Opened = Awaited<ReturnType<ReturnType<typeof device>["open"]>>;

function card({ logic }: Opened, theme: string) {
  return logic.themeShop.cards.value.find((shown) => shown.theme === theme);
}

async function buy(opened: Opened, theme: "meadow" | "deep_sea"): Promise<void> {
  opened.logic.themeShop.ask(theme);
  await opened.logic.themeShop.buy();
  await settled();
}

test("SCREEN-083 the themes are asked for only where the account screen, the onboarding or the themes screen shows", async () => {
  const made = device();
  const opened = await made.open();

  expect(made.asked).not.toHaveBeenCalled();
  opened.logic.navigation.open("account");
  await settled();
  expect(made.asked).toHaveBeenCalledTimes(1);
  await opened.show();
  expect(made.asked).toHaveBeenCalledTimes(2);
  opened.logic.navigation.home();
  await settled();
  expect(made.asked).toHaveBeenCalledTimes(2);
});

test("SCREEN-083 a reader without a goal gets the themes in the onboarding", async () => {
  const made = device(0, { ...bookworm, goals: [] });

  await made.open();

  expect(made.asked).toHaveBeenCalled();
});

test.each([
  [0, { message: "themesNoPoints", values: {} }],
  [1, { message: "balanceOne", values: { count: "1" } }],
  [240, { message: "balanceMany", values: { count: "240" } }],
])("SCREEN-083 the themes screen tells a balance of %i in a sentence", async (points, line) => {
  const opened = await device(points).open();

  await opened.show();

  expect(opened.logic.themeShop.points.value).toEqual(line);
});

test.each([
  [699, "tooDear", { message: "themeTooDear", values: { price: "700", more: "1" } }],
  [700, "forSale", { message: "themePrice", values: { price: "700" } }],
  [701, "forSale", { message: "themePrice", values: { price: "700" } }],
])("SCREEN-083 SCREEN-085 with %i dog-ears the card of a theme of 700 is %s", async (points, state, line) => {
  const opened = await device(points).open();

  await opened.show();

  expect(card(opened, "meadow")).toMatchObject({ state, line, name: "Meadow", question: null });
});

test.each([
  ["streak_days", 30, 0, "themeEarnStreak"],
  ["streak_days", 30, 1, "themeEarnStreakOne"],
  ["finished_books", 5, 3, "themeEarnBooks"],
  ["met_challenges", 5, 1, "themeEarnChallenges"],
])("SCREEN-083 a theme of %s tells what earns it and how far the reader is", async (kind, target, reached, message) => {
  const made = device();
  made.asked.mockResolvedValue({
    kind: "confirmed",
    data: { points: 0, themes: [{ theme: "campfire", owned: false, condition: { kind, target, reached } }] },
  });
  const opened = await made.open();

  await opened.show();

  expect(card(opened, "campfire")).toMatchObject({
    state: "toEarn",
    line: { message, values: { target: String(target), reached: String(reached) } },
  });
});

test("SCREEN-083 an owned theme and the chosen one say so, also a chosen one that is not owned any more", async () => {
  const made = device(0, { ...bookworm, theme: "campfire" });
  made.server.giveTheme(bookworm, "meadow");
  const opened = await made.open();

  await opened.show();

  expect(card(opened, "meadow")).toMatchObject({ state: "owned", line: { message: "themeOwned" } });
  expect(card(opened, "campfire")).toMatchObject({ state: "chosen", line: { message: "themeChosen" } });
});

test("SCREEN-083 the cards stand in the order of the list, without a theme or a condition that the app does not know", async () => {
  const made = device();
  const themes: readonly OfferedTheme[] = [
    { theme: "sepia", owned: false, price: 700 },
    { theme: "meadow", owned: false, price: 700 },
    { theme: "campfire", owned: false, condition: { kind: "pages", target: 9, reached: 0 } },
    { theme: "deep_sea", owned: false, price: 1400 },
  ];
  made.asked.mockResolvedValue({ kind: "confirmed", data: { points: 0, themes } });
  const opened = await made.open();

  await opened.show();

  expect(opened.logic.themeShop.cards.value.map(({ theme }) => theme)).toEqual(["meadow", "deep_sea"]);
});

describe("SCREEN-085 a purchase is confirmed", () => {
  test("the question names the price and what is left, and Not now sends nothing", async () => {
    const made = device(740);
    const opened = await made.open();
    await opened.show();

    opened.logic.themeShop.ask("meadow");

    expect(card(opened, "meadow")?.question).toEqual({
      message: "themeBuyQuestion",
      values: { name: "Meadow", price: "700", rest: "40" },
    });
    opened.logic.themeShop.cancel();
    expect(card(opened, "meadow")?.question).toBeNull();
    await opened.logic.themeShop.buy();
    expect(made.bought).not.toHaveBeenCalled();
  });

  test("a second question closes the first, and none stands for a theme that costs more than the balance", async () => {
    const opened = await device(1400).open();
    await opened.show();

    opened.logic.themeShop.ask("meadow");
    opened.logic.themeShop.ask("deep_sea");

    expect(card(opened, "meadow")?.question).toBeNull();
    expect(card(opened, "deep_sea")?.question).not.toBeNull();
    opened.logic.themeShop.ask("strawberry");
    expect(card(opened, "strawberry")?.question).toBeNull();
  });

  test("the confirmed purchase shows the theme as owned, says so and tells the new balance, without choosing it", async () => {
    const made = device(740);
    const opened = await made.open();
    await opened.show();

    await buy(opened, "meadow");

    expect(made.bought).toHaveBeenCalledExactlyOnceWith("meadow", 700);
    expect(card(opened, "meadow")).toMatchObject({ state: "owned", question: null });
    expect(opened.logic.themeShop.notice.value).toEqual({ message: "themeBought", values: { name: "Meadow" } });
    expect(opened.logic.themeShop.points.value).toEqual({ message: "balanceMany", values: { count: "40" } });
    expect(opened.logic.theme.value).toBeNull();
    expect(opened.logic.settings.theme.options.value).toEqual(["light", "dark", "meadow"]);
  });

  test("a second tap while a purchase is under way sends nothing", async () => {
    const made = device(2100);
    const opened = await made.open();
    await opened.show();
    made.server.pause();

    opened.logic.themeShop.ask("meadow");
    const first = opened.logic.themeShop.buy();
    expect(opened.logic.themeShop.sending.value).toBe(true);
    opened.logic.themeShop.ask("deep_sea");
    await opened.logic.themeShop.buy();
    made.server.resume();
    await first;

    expect(made.bought).toHaveBeenCalledTimes(1);
    expect(opened.logic.themeShop.sending.value).toBe(false);
  });

  test("leaving the screen forgets the question and the notice", async () => {
    const opened = await device(740).open();
    await opened.show();
    opened.logic.themeShop.ask("meadow");

    opened.logic.navigation.home();
    await settled();
    await opened.show();

    expect(card(opened, "meadow")?.question).toBeNull();

    await buy(opened, "meadow");
    opened.logic.navigation.home();
    await settled();
    await opened.show();
    expect(opened.logic.themeShop.notice.value).toBeNull();
  });
});

describe("DEVICE-023 a purchase needs a connection", () => {
  test("without an answer the theme is not shown as owned, the app says it does not know and asks again", async () => {
    const made = device(740);
    const opened = await made.open();
    await opened.show();
    made.server.goDown();
    const before = made.asked.mock.calls.length;

    await buy(opened, "meadow");

    expect(card(opened, "meadow")?.state).toBe("forSale");
    expect(opened.logic.themeShop.notice.value).toEqual({ message: "themeBuyUnknown", values: {} });
    expect(made.asked.mock.calls.length).toBeGreaterThan(before);
  });

  test("a purchase whose answer was lost shows as owned at the next answer", async () => {
    const made = device(740);
    const opened = await made.open();
    await opened.show();
    made.bought.mockImplementationOnce(async (theme) => {
      made.server.giveTheme(bookworm, theme);
      await settled();
      return { kind: "unreachable" };
    });

    await buy(opened, "meadow");

    expect(card(opened, "meadow")?.state).toBe("owned");
    expect(opened.logic.themeShop.notice.value).toEqual({ message: "themeBought", values: { name: "Meadow" } });
  });

  test.each([
    ["balance_too_low", "rejectionBalanceTooLow"],
    ["theme_not_for_sale", "rejectionThemeNotForSale"],
  ] as const)("a refusal with %s is said, and the themes are asked for again", async (code, message) => {
    const made = device(740);
    const opened = await made.open();
    await opened.show();
    made.bought.mockResolvedValueOnce({ kind: "rejected", code });
    const before = made.asked.mock.calls.length;

    await buy(opened, "meadow");

    expect(card(opened, "meadow")?.state).toBe("forSale");
    expect(opened.logic.themeShop.notice.value).toEqual({ message, values: {} });
    expect(made.asked.mock.calls.length).toBe(before + 1);
  });

  test("a theme that is owned already shows as owned without an error", async () => {
    const made = device(740);
    const opened = await made.open();
    await opened.show();
    made.server.giveTheme(bookworm, "meadow");

    await buy(opened, "meadow");

    expect(card(opened, "meadow")?.state).toBe("owned");
    expect(opened.logic.themeShop.notice.value).toBeNull();
  });

  test("an ended sign-in sends the reader to sign in, and nothing is bought", async () => {
    const made = device(740);
    const opened = await made.open();
    await opened.show();
    made.server.endSignIn();

    await buy(opened, "meadow");

    expect(opened.logic.view.screen.value).toBe("signIn");
  });

  test("before the sign-in is confirmed nothing is sent", async () => {
    const made = device(740);
    await (await made.open()).show();
    made.server.goDown();
    const opened = await made.open();
    await opened.show();

    await buy(opened, "meadow");

    expect(made.bought).not.toHaveBeenCalled();
    expect(card(opened, "meadow")?.state).toBe("forSale");
    expect(opened.logic.themeShop.notice.value).toEqual({ message: "tryAgainLater", values: {} });
  });
});

test("SCREEN-060 SCREEN-083 the balance of the books screen has the new points, also offline", async () => {
  const made = device(740);
  const opened = await made.open();
  await opened.show();
  await buy(opened, "meadow");
  made.server.goDown();

  opened.logic.navigation.home();
  await settled();

  expect(opened.logic.balance.line.value).toEqual({ message: "balanceMany", values: { count: "40" } });
  const later = await made.open();
  expect(later.logic.balance.line.value).toEqual({ message: "balanceMany", values: { count: "40" } });
});

describe("DEVICE-022 the themes are kept on the device", () => {
  async function seen(made: ReturnType<typeof device>): Promise<void> {
    made.server.giveTheme(bookworm, "meadow");
    const opened = await made.open();
    await opened.show();
  }

  test("the list and the choices show after a reload without a connection", async () => {
    const made = device(240);
    await seen(made);
    made.server.goDown();

    const opened = await made.open();
    await opened.show();

    expect(card(opened, "meadow")?.state).toBe("owned");
    expect(opened.logic.settings.theme.options.value).toEqual(["light", "dark", "meadow"]);
    expect(opened.logic.themeShop.notice.value).toEqual({ message: "serverUnreachable", values: {} });
  });

  test("a sign-out takes the list off the device", async () => {
    const made = device();
    await seen(made);
    expect(made.storage.getItem(key)).not.toBeNull();
    const opened = await made.open();

    await opened.logic.signOut.signOut();
    await settled();

    expect(made.storage.getItem(key)).toBeNull();
  });

  test("another account sees nothing of the list", async () => {
    const made = device();
    await seen(made);
    made.server.holdSignIn(storyteller);
    made.asked.mockResolvedValue({ kind: "unreachable" });

    const opened = await made.open();
    await opened.show();

    expect(opened.logic.themeShop.cards.value).toEqual([]);
  });

  test("a damaged stored list is a fault and counts as none", async () => {
    const made = device();
    made.storage.setItem(key, JSON.stringify({ points: 1, themes: [{ theme: "meadow" }] }));
    made.asked.mockResolvedValue({ kind: "unreachable" });

    const opened = await made.open();
    await opened.show();

    expect(opened.logic.themeShop.cards.value).toEqual([]);
    expect(takeFaults()).toContainEqual({ kind: "unreadableStoredValue", value: "themes" });
  });

  test("without a list and without a connection the screen says why", async () => {
    const made = device();
    const first = await made.open();
    made.server.goDown();

    await first.show();

    expect(first.logic.themeShop.cards.value).toEqual([]);
    expect(first.logic.themeShop.points.value).toBeNull();
    expect(first.logic.themeShop.notice.value).toEqual({ message: "serverUnreachable", values: {} });
  });
});

test("SCREEN-083 the screen says that the colours are on their way", async () => {
  const made = device();
  const opened = await made.open();
  made.server.pause();

  opened.logic.navigation.open("themes");
  expect(opened.logic.themeShop.notice.value).toEqual({ message: "themesAwaited", values: {} });
  made.server.resume();
  await settled();

  expect(opened.logic.themeShop.notice.value).toBeNull();
});

test("THEME-007 a choice that is refused says why, and the themes are asked for again", async () => {
  const made = device();
  made.asked.mockResolvedValue({
    kind: "confirmed",
    data: { points: 0, themes: [{ theme: "meadow", owned: true, price: 700 }] },
  });
  const opened = await made.open();
  await opened.show();
  const before = made.asked.mock.calls.length;

  await opened.logic.themeShop.use("meadow");
  await settled();

  expect(opened.logic.settings.theme.failure.value).toBe("rejectionThemeNotOwned");
  expect(made.asked.mock.calls.length).toBeGreaterThan(before);
});
