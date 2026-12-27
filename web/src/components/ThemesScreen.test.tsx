import { effect } from "@preact/signals";
import { screen, waitFor, within } from "@testing-library/preact";
import { expect, onTestFinished, test, vi } from "vitest";

import { bookworm, device, follow, fox, heading, press, said } from "../test/app";
import { pageTheme } from "../theme";

/** Bookworm with so many dog-ears, on the themes screen. */
async function onTheThemes(points: number) {
  const made = device([fox]);
  made.server.holdSignIn(bookworm);
  made.server.givePoints(bookworm, points);
  const app = await made.open();
  await heading("Books");
  follow("Your account");
  await heading("Your account");
  follow("Get more colours");
  await heading("Colours");
  return { ...made, ...app };
}

async function card(name: string): Promise<HTMLElement> {
  return screen.findByRole("article", { name });
}

test("SCREEN-083 the screen shows the balance and each further theme in its own colours", async () => {
  await onTheThemes(240);

  await card("Meadow");

  expect(screen.getAllByRole("article").map((shown) => shown.dataset["theme"])).toEqual([
    "meadow",
    "deep_sea",
    "strawberry",
    "campfire",
    "treasure_map",
    "northern_lights",
  ]);
  expect(screen.getByRole("main").textContent).toContain("You have 240 dog-ears.");
  expect((await card("Meadow")).textContent).toContain("700 dog-ears. You need 460 more.");
  expect((await card("Campfire")).textContent).toContain("Read 30 days in a row. Your longest streak so far: 0 days.");
});

test("SCREEN-085 without enough dog-ears there is no button", async () => {
  await onTheThemes(240);

  expect(within(await card("Meadow")).queryByRole("button")).toBeNull();
  expect(within(await card("Campfire")).queryByRole("button")).toBeNull();
});

test("SCREEN-085 SCREEN-054 a reader buys a theme after a question, and then uses its colours", async () => {
  const { logic } = await onTheThemes(740);
  const page = document.createElement("html");
  const showTheme = pageTheme(page, [], () => "");
  onTestFinished(
    effect(() => {
      showTheme(logic.theme.value);
    }),
  );
  const meadow = await card("Meadow");

  press("Buy “Meadow”");

  expect(meadow.contains(document.activeElement)).toBe(true);
  expect(document.activeElement?.textContent).toBe("Buy “Meadow” for 700 dog-ears? You keep 40. You cannot undo this.");
  press("Yes, buy it");
  expect(document.activeElement).toBe(screen.getByRole("heading", { level: 1, name: "Colours" }));
  await waitFor(() => {
    expect(meadow.textContent).toContain("This one is yours.");
  });
  expect(said().statuses).toContain("“Meadow” is yours.");
  expect(screen.getByRole("main").textContent).toContain("You have 40 dog-ears.");
  expect(page.dataset["theme"]).toBeUndefined();

  press("Use these colours: Meadow");

  await waitFor(() => {
    expect(meadow.textContent).toContain("You use these colours now.");
  });
  expect(page.dataset["theme"]).toBe("meadow");
});

test("SCREEN-085 Not now leaves everything as it was", async () => {
  await onTheThemes(740);
  await card("Meadow");
  press("Buy “Meadow”");

  press("Not now");

  expect(screen.queryByRole("button", { name: "Yes, buy it" })).toBeNull();
  expect(screen.getByRole("button", { name: "Buy “Meadow”" })).toBeDefined();
});

test("DEVICE-023 a purchase without a connection is not shown as owned, and the screen says why", async () => {
  const { server } = await onTheThemes(740);
  const meadow = await card("Meadow");
  press("Buy “Meadow”");
  server.goDown();

  press("Yes, buy it");

  await waitFor(() => {
    expect(said().statuses).toContain("The app does not know whether you bought it. It looks again.");
  });
  expect(meadow.textContent).not.toContain("This one is yours.");
});

test("THEME-007 a choice that is refused is told on the screen", async () => {
  const { server } = await onTheThemes(0);
  await card("Meadow");
  vi.spyOn(server, "listThemes").mockResolvedValue({
    kind: "confirmed",
    data: { points: 0, themes: [{ theme: "meadow", owned: true, price: 700 }] },
  });
  follow("Your account");
  await heading("Your account");
  follow("Get more colours");
  await heading("Colours");

  (await screen.findByRole("button", { name: "Use these colours: Meadow" })).click();

  await waitFor(() => {
    expect(said().alerts).toContain("These colours are not yours yet.");
  });
});
