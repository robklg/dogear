import { effect } from "@preact/signals";
import { screen, waitFor } from "@testing-library/preact";
import { expect, onTestFinished, test } from "vitest";

import { settingIds, settingQuestions, type Account, type Book } from "../logic";
import { locale, localeFor, messages } from "../messages";
import {
  bookworm,
  choose,
  device,
  enter,
  follow,
  fox,
  heading,
  openCheckBook,
  openFindBook,
  press,
  said,
  signInAsBookworm,
  startReading,
  stopReadingToHandIn,
  valueOf,
  type Device,
} from "../test/app";

/** Bookworm before the onboarding. */
const newcomer: Account = { ...bookworm, goals: [], bookLanguages: [] };

function newDevice(householdBooks: readonly Book[] = [fox]): Device {
  return device(householdBooks, newcomer);
}

/** The account as the core server holds it now. */
async function held({ server }: Device): Promise<Account> {
  const answer = await server.getAccount();
  if (answer.kind !== "confirmed") {
    throw new Error(`The stand-in answered ${answer.kind}.`);
  }
  return answer.data;
}

const appLanguageQuestion = "Which language should the app speak?";
const goalsQuestion = "What do you want to get better at?";

function check(name: string): void {
  screen.getByRole("checkbox", { name }).click();
}

/** From the first step to the last one, keeping what is shown. */
async function toTheGoals(): Promise<void> {
  await heading(appLanguageQuestion);
  press("Next");
  await heading("Which languages do you read in?");
  press("Next");
  await heading("Which colours should the app have?");
  press("Next");
  await heading(goalsQuestion);
}

test("SCREEN-049 SCREEN-050 a reader without a goal chooses each setting, one at a time, and sees the books", async () => {
  const made = newDevice();
  made.server.holdSignIn(newcomer);
  const { logic } = await made.open();
  // As `startApp` does: the app speaks the language of the account.
  onTestFinished(
    effect(() => {
      locale.value = localeFor([logic.appLanguage.value]);
    }),
  );

  await heading(appLanguageQuestion);
  expect(screen.getByRole("main").textContent).toContain("Step 1 of 4");
  expect(screen.getByRole("main").textContent).toContain("Hello, Bookworm!");
  expect(screen.queryByRole("button", { name: "Back" })).toBeNull();
  choose("Language of the app", "Nederlands");
  await heading("Welke taal moet de app spreken?");
  press("Volgende");
  await heading("In welke talen lees je?");
  choose("Een taal toevoegen", "Frans");
  await waitFor(async () => {
    expect((await held(made)).bookLanguages).toContain("fr");
  });
  press("Volgende");
  await heading("Welke kleuren moet de app hebben?");
  choose("Kleuren van de app", "Donker");
  await waitFor(async () => {
    expect((await held(made)).theme).toBe("dark");
  });
  press("Volgende");
  await heading("Waar wil je beter in worden?");
  expect(screen.getByRole("button", { name: "Klaar" }).getAttribute("aria-disabled")).toBe("true");
  check("Sneller lezen");
  await waitFor(async () => {
    expect((await held(made)).goals).toEqual(["reading_speed"]);
  });
  press("Klaar");

  await heading("Boeken");
  follow("Je account");
  await heading("Je account");
  expect(screen.getByRole("checkbox", { name: "Sneller lezen", checked: true })).toBeDefined();
  expect(valueOf("Taal van de app")).toBe("nl");
  expect(valueOf("Kleuren van de app")).toBe("dark");
  expect(screen.getByRole("button", { name: "Frans weghalen" })).toBeDefined();
});

test("SCREEN-049 SCREEN-001 Back shows the step before, and each step takes the focus on its question", async () => {
  const { server, open } = newDevice();
  server.holdSignIn(newcomer);
  await open();

  for (const [index, id] of settingIds.entries()) {
    const question = await heading(messages.value[settingQuestions[id]]);
    expect(document.activeElement).toBe(question);
    if (index < settingIds.length - 1) {
      press("Next");
    }
  }
  press("Back");

  expect(document.activeElement).toBe(await heading("Which colours should the app have?"));
});

test.each([
  ["en", "Which colours should the app have?", "Colours of the app", ["Light or dark, as this device", "Light", "Dark", "Meadow"]],
  ["nl", "Welke kleuren moet de app hebben?", "Kleuren van de app", ["Licht of donker, zoals dit apparaat", "Licht", "Donker", "Bloemenwei"]],
] as const)(
  "SCREEN-049 SCREEN-055 the step of the theme in %s offers what the account owns and names no other",
  async (language, question, label, choices) => {
    const { server, open } = newDevice();
    server.holdSignIn(newcomer);
    server.giveTheme(newcomer, "meadow");
    const { logic } = await open();
    onTestFinished(() => {
      locale.value = "en";
    });
    locale.value = language;
    for (const id of settingIds) {
      if (id === "theme") {
        break;
      }
      await heading(messages.value[settingQuestions[id]]);
      press(messages.value.onboardingNext);
    }

    await heading(question);

    await waitFor(() => {
      expect(
        [...screen.getByRole<HTMLSelectElement>("combobox", { name: label }).options].map((option) => option.text),
      ).toEqual(choices);
    });
    expect(screen.queryByRole("link", { name: messages.value.themesLink })).toBeNull();
    expect(logic.view.screen.value).toBe("onboarding");
  },
);

test("SCREEN-049 the onboarding follows a sign-in", async () => {
  const { open } = newDevice();
  await open();
  await heading("Sign in");

  signInAsBookworm();

  expect(await heading(appLanguageQuestion)).toBeDefined();
});

test("SCREEN-049 a parent gets no onboarding", async () => {
  const parent: Account = { ...newcomer, role: "parent" };
  const { server, open } = device([fox], parent);
  server.holdSignIn(parent);

  await open();

  expect(await heading("Books")).toBeDefined();
});

// The device knows a reader who is signed in and has no goal, as after an
// update of the app, and opens it while the core server cannot be reached.
async function openOffline(made: Device): Promise<() => Promise<void>> {
  made.server.holdSignIn(newcomer);
  const first = await made.open();
  await heading(appLanguageQuestion);
  first.close();
  made.server.goDown();
  const app = await made.open();
  await heading("Books");
  return async () => {
    made.server.comeUp();
    await app.logic.wake();
  };
}

test("SCREEN-009 SCREEN-049 the onboarding opens once the sign-in is confirmed, and the typed values stay", async () => {
  const made = newDevice();
  const comeBack = await openOffline(made);
  await openCheckBook();
  enter("Title", "The Lighthouse Cat");
  enter("Number of pages (you can skip this)", "96");

  await comeBack();
  await toTheGoals();
  check("Understanding what I read");
  await waitFor(async () => {
    expect((await held(made)).goals).toEqual(["comprehension"]);
  });
  press("Done");

  await heading("Check your book");
  expect(valueOf("Title")).toBe("The Lighthouse Cat");
  expect(valueOf("Number of pages (you can skip this)")).toBe("96");
});

test("SCREEN-009 SCREEN-049 the search text of the find-book screen is there after the onboarding", async () => {
  const made = newDevice();
  const comeBack = await openOffline(made);
  await openFindBook();
  enter("Which book are you reading?", "lighthouse");

  await comeBack();
  await toTheGoals();
  check("Learning new words");
  await waitFor(async () => {
    expect((await held(made)).goals).toEqual(["vocabulary"]);
  });
  press("Done");

  await heading("Find your book");
  expect(valueOf("Which book are you reading?")).toBe("lighthouse");
});

test("SCREEN-051 SCREEN-052 the onboarding is finished later, and a reading session comes before it", async () => {
  const { server, open } = newDevice();
  server.holdSignIn(newcomer);
  const app = await open();
  await toTheGoals();
  expect(screen.queryByRole("button", { name: "Finish later" })).toBeNull();
  server.goDown();

  check("Reading faster");

  await waitFor(() => {
    expect(said().alerts).toEqual([messages.value.tryAgainLater]);
  });
  press("Finish later");
  await heading("Books");
  await startReading();
  app.close();
  server.comeUp();

  await open();

  await heading("You are reading");
  expect(screen.queryByRole("heading", { name: appLanguageQuestion })).toBeNull();
  // Without a goal no summary is asked.
  await stopReadingToHandIn();
  press("Hand in");
  await heading("Well done!");
  press("Done");
  expect(await heading(appLanguageQuestion)).toBeDefined();
});

test("SCREEN-049 the account screen is reached from a step, and Back returns to it", async () => {
  const made = newDevice();
  made.server.holdSignIn(newcomer);
  made.history.visit("/books/find");
  await made.open();
  await heading(appLanguageQuestion);
  press("Next");

  follow("Your account");
  await heading("Your account");
  expect(screen.getByRole("button", { name: "Sign out" })).toBeDefined();
  press("Back");

  await heading("Which languages do you read in?");
  press("Next");
  press("Next");
  check("Reading faster");
  await waitFor(async () => {
    expect((await held(made)).goals).toEqual(["reading_speed"]);
  });
  press("Done");
  await heading("Find your book");
});
