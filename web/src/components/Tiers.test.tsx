import { fireEvent, render, screen, waitFor, within } from "@testing-library/preact";
import { expect, test, vi } from "vitest";

import { createLogic, type Account } from "../logic";
import { knownLanguage } from "../mock/language";
import {
  bookworm,
  choose,
  device,
  enter,
  fox,
  heading,
  press,
  said,
  startReading,
  stopReading,
  stopReadingToHandIn,
  valueOf,
  type Device,
  type OpenApp,
} from "../test/app";
import {
  fakeClock,
  fakeCoreServer,
  fakeCoverPixels,
  fakeCoverStore,
  fakeCovers,
  fakeHistory,
  fakePhotoScaler,
  fakePhotoStore,
  fakeScheduler,
  fakeStorage,
  fakeUuid,
  fakeUuidSource,
  pagePhoto,
  settled,
  type FakeCoreServer,
} from "../test/fakes";
import { App } from "./App";

const summaryLabel = "Say in your own words what happened.";
const optional = "You can also hand in without writing.";
// Another reader than bookworm, whose tier the household of the device holds already.
const young = { ...bookworm, id: "00000000-0000-4000-8000-00000000000e", name: "Sprout" } as const;
const starter: Account = { ...young, tier: "starter" };
/** What the core server is sent to hand in without a summary. */
const withoutSummary: unknown = { completedAt: expect.any(String) as unknown };

/** A device on which a reader has started to read, with the app open. */
async function deviceReading(account: Account): Promise<Device & OpenApp> {
  const made = device();
  made.server.holdSignIn(account);
  const app = await made.open();
  await screen.findByRole("button", { name: "Open The Fox and the Crow" });
  await startReading();
  made.clock.advance(20 * 60_000);
  return { ...made, ...app };
}

/** A device on which a reader who is asked a summary has read and stopped. */
async function deviceAfterReading(account: Account): Promise<Device & OpenApp> {
  const made = await deviceReading(account);
  await stopReading();
  return made;
}

/** The same for a reader who is asked none. */
async function deviceBeforeHandIn(account: Account): Promise<Device & OpenApp> {
  const made = await deviceReading(account);
  await stopReadingToHandIn();
  return made;
}

function handInButton(): HTMLButtonElement {
  return screen.getByRole<HTMLButtonElement>("button", { name: "Hand in" });
}

function isAvailable(button: HTMLButtonElement): boolean {
  return button.getAttribute("aria-disabled") !== "true" && !button.disabled;
}

// The goal vocabulary adds the words screen before the hand-in, which WordsScreen.test.tsx covers.
const goalless: Account = { ...young, goals: ["reading_speed"] };

test.each([
  ["starter", "comprehension"],
  ["starter", "reading_speed"],
  ["explorer", "reading_speed"],
  ["navigator", "reading_speed"],
] as const)(
  "SCREEN-031 a reader of the tier %s with the goal %s is asked no summary, and hands in without one",
  async (tier, goal) => {
    const { server } = await deviceBeforeHandIn({ ...young, tier, goals: [goal] });
    const text = (): string => screen.getByRole("main").textContent;
    expect(screen.queryByRole("textbox")).toBeNull();
    expect(text()).toContain("The Fox and the Crow");
    expect(text()).toContain("You read for 20 minutes.");
    expect(text()).not.toContain(optional);

    press("Hand in");
    await heading("Well done!");

    await waitFor(() => {
      expect(server.received.map((write) => write.kind)).toEqual(["start", "stop", "summary"]);
    });
    expect(server.received.at(-1)?.content).toEqual(withoutSummary);
    expect(text()).toContain("Your reading is saved.");
    expect(text()).not.toContain("Your score");
    expect(text()).not.toContain("Your summary");
  },
);

test.each(["navigator"] as const)(
  "SCREEN-031 SCREEN-026 a reader of the tier %s with the goal comprehension has to write a summary",
  async (tier) => {
    const { server } = await deviceAfterReading({ ...young, tier });
    expect(screen.getByRole("main").textContent).not.toContain(optional);
    expect(isAvailable(handInButton())).toBe(false);

    enter(summaryLabel, "  \n ");
    expect(isAvailable(handInButton())).toBe(false);
    enter(summaryLabel, "A fox outwits a crow.");
    press("Hand in");
    await heading("Well done!");

    await waitFor(() => {
      expect(server.received.at(-1)?.content).toMatchObject({ text: "A fox outwits a crow." });
    });
  },
);

test.each([
  ["gained", ["reading_speed"], ["comprehension"], false],
  ["dropped", ["comprehension"], ["reading_speed"], true],
] as const)(
  "SCREEN-031 the goals of the reading session decide after the account %s the goal comprehension",
  async (_, atStart, later, asked) => {
    const made = await deviceReading({ ...young, goals: atStart });
    await made.server.setGoals(later);
    await made.logic.wake();

    press("Stop reading");
    await heading("Show your pages");
    press("Skip");

    await heading(asked ? "What did you read?" : "Ready to hand in?");
    expect(screen.queryByRole("textbox") !== null).toBe(asked);
  },
);

test("SCREEN-031 a reading session without goals is asked no summary", async () => {
  // A parent reads without a goal, so the reading session records none.
  await deviceBeforeHandIn({ ...young, role: "parent", goals: [] });

  expect(screen.queryByRole("textbox")).toBeNull();
});

test.each([
  ["comprehension", "What did you read?"],
  ["reading_speed", "Ready to hand in?"],
] as const)(
  "SCREEN-031 a reading session that was started elsewhere with the goal %s is asked by it",
  async (goal, title) => {
    const made = device();
    made.server.holdSignIn(goalless);
    const id = fakeUuid(900);
    await made.server.startReadingSession(id, { bookId: fox.id, startedAt: "2026-01-01T10:00:00Z", goals: [goal] });
    await made.server.stopReading(id, { stoppedAt: "2026-01-01T10:20:00Z" });
    await made.open();
    await screen.findByRole("button", { name: "Open The Fox and the Crow, with an unfinished reading session" });
    press("Open The Fox and the Crow, with an unfinished reading session");
    await heading(fox.title);
    await screen.findByRole("button", { name: "Go on" });
    press("Go on");
    await heading("Show your pages");
    press("Skip");

    await heading(title);
  },
);

test("SCREEN-031 text that the device holds is shown where none is asked, and is handed in as a summary", async () => {
  const made = await deviceReading(goalless);
  press("Stop reading");
  await heading("Show your pages");
  // Typed before the change, when every reader had the field.
  made.logic.reading.changeDraft("A fox outwits a crow.");
  press("Skip");

  await heading("What did you read?");
  expect(valueOf(summaryLabel)).toBe("A fox outwits a crow.");
  expect(screen.getByRole("main").textContent).toContain(optional);
  press("Hand in");
  await heading("Well done!");

  await waitFor(() => {
    expect(made.server.received.at(-1)?.content).toMatchObject({ text: "A fox outwits a crow." });
  });
  expect(screen.getByRole("main").textContent).toContain("Your summary is saved.");
});

test("SCREEN-031 text that the device holds can be cleared, and the field stays", async () => {
  const made = await deviceReading(goalless);
  press("Stop reading");
  await heading("Show your pages");
  made.logic.reading.changeDraft("A fox outwits a crow.");
  press("Skip");
  await heading("What did you read?");

  enter(summaryLabel, "");
  await settled();
  expect(screen.getByLabelText(summaryLabel)).toBeDefined();
  expect(isAvailable(handInButton())).toBe(true);
  press("Hand in");
  await heading("Well done!");

  await waitFor(() => {
    expect(made.server.received.at(-1)?.content).toEqual(withoutSummary);
  });
});

test("SCREEN-031 DEVICE-007 a refused summary can be changed where none is asked", async () => {
  const made = await deviceReading(goalless);
  press("Stop reading");
  await heading("Show your pages");
  made.logic.reading.changeDraft("A fox outwits a crow, at length.");
  press("Skip");
  await heading("What did you read?");
  made.server.rejectNext("summary", "summary_too_long");

  press("Hand in");

  await heading("What did you read?");
  await waitFor(() => {
    expect(said().alerts).toEqual(["Your summary is too long. Make it shorter."]);
  });
  expect(valueOf(summaryLabel)).toBe("A fox outwits a crow, at length.");
  enter(summaryLabel, "A fox outwits a crow.");
  press("Hand in");
  await heading("Well done!");
});

test("SCREEN-031 SCAN-028 the screen without the field warns of the photos", async () => {
  const made = await deviceReading(goalless);
  press("Stop reading");
  await heading("Show your pages");
  made.server.cutOffNextScan();
  made.logic.scanning.add(pagePhoto());
  await settled();
  press("Done");

  await heading("Ready to hand in?");
  await waitFor(() => {
    expect(said().statuses).toContain("Page 12 is better taken again.");
  });
  expect(screen.getByRole("button", { name: "Show photos" })).toBeDefined();
});

test("SCREEN-031 a hand-in without a summary that was made during an outage is sent after a reload", async () => {
  const made = await deviceBeforeHandIn(starter);
  made.server.goDown();

  press("Hand in");
  await heading("Well done!");
  made.close();
  made.server.comeUp();
  await made.open();
  await settled();

  await waitFor(() => {
    expect(made.server.received.at(-1)?.content).toEqual(withoutSummary);
  });
});

const parent: Account = {
  id: "00000000-0000-4000-8000-00000000000c",
  name: "Storyteller",
  role: "parent",
  bookLanguages: [knownLanguage("en")],
  tier: "navigator",
  goals: [],
};

// A year that stays that of a young child, whenever the test runs.
const YOUNG = `${String(new Date().getFullYear() - 5)}-01-01`;

async function household(): Promise<FakeCoreServer> {
  const server = fakeCoreServer([parent, bookworm]);
  server.holdSignIn(parent);
  const storage = fakeStorage();
  storage.setItem(`dogear.chosenReader.${parent.id}`, JSON.stringify({ readerId: bookworm.id }));
  const logic = createLogic({
    api: server,
    covers: fakeCovers,
    photos: fakePhotoScaler(),
    photoStore: fakePhotoStore(),
    coverStore: fakeCoverStore(),
    coverPixels: fakeCoverPixels(),
    storage,
    history: fakeHistory("/household/reader/settings"),
    clock: fakeClock(),
    scheduler: fakeScheduler(),
    newId: fakeUuidSource(),
    bookLanguage: knownLanguage("en"),
    reload: () => undefined,
  });
  render(<App logic={logic} />);
  await logic.wake();
  await heading("Settings of Bookworm");
  return server;
}

function reader() {
  return within(screen.getByRole("main"));
}

/** Type the birth date and leave the field. */
function giveBirthDate(value: string): void {
  enter("Birth date", value);
  fireEvent.blur(reader().getByLabelText("Birth date"));
}

function tierOptions(): (string | null)[] {
  return within(reader().getByLabelText("Tier"))
    .getAllByRole("option")
    .map((option) => option.textContent);
}

const UNKNOWN_AGE = "By age (Navigator)";
const EVERY_TIER = ["Starter", "Explorer", "Navigator"];

function chosenTier(): string | undefined {
  return reader().getByLabelText<HTMLSelectElement>("Tier").selectedOptions[0]?.textContent ?? undefined;
}

test("SCREEN-032 without a birth date the parent is offered each tier and the tier by age", async () => {
  const server = await household();

  expect(reader().getByLabelText("Birth date")).toBeTruthy();
  expect(tierOptions()).toEqual([UNKNOWN_AGE, ...EVERY_TIER]);
  expect(chosenTier()).toBe(UNKNOWN_AGE);
  const setTier = vi.spyOn(server, "setTier");
  choose("Tier", "Explorer");
  await waitFor(() => {
    expect(chosenTier()).toBe("Explorer");
  });
  expect(setTier).toHaveBeenLastCalledWith(bookworm.id, { givenTier: "explorer" });
});

const asked = "A summary is asked after reading, with the goal “Understanding what I read”.";
const skippable = `${asked} The reader can skip it.`;
const notAsked = "No summary is asked after reading.";

test("SCREEN-031 the settings screen of a reader says whether a summary can be asked at a tier", async () => {
  await household();
  const section = screen.getByRole("main");
  expect(section.textContent).toContain(asked);
  expect(section.textContent).not.toContain("The reader can skip it.");

  giveBirthDate(YOUNG);
  await waitFor(() => {
    expect(section.textContent).toContain(notAsked);
  });
  choose("Tier", "Explorer");
  await waitFor(() => {
    expect(section.textContent).toContain(skippable);
  });
});

test("SCREEN-032 with a birth date the parent is offered each tier, also below that of the age", async () => {
  await household();

  giveBirthDate("2000-01-01");

  await waitFor(() => {
    expect(tierOptions()).toEqual(["By age (Navigator)", ...EVERY_TIER]);
  });
  choose("Tier", "Starter");
  const section = screen.getByRole("main");
  await waitFor(() => {
    expect(section.textContent).toContain(notAsked);
  });
  expect(chosenTier()).toBe("Starter");
  choose("Tier", "By age (Navigator)");
  await waitFor(() => {
    expect(section.textContent).toContain(asked);
  });
  expect(chosenTier()).toBe("By age (Navigator)");
});

test("SCREEN-032 a given tier that equals that of the age shows as given, and stays without a birth date", async () => {
  await household();
  giveBirthDate("2000-01-01");
  await waitFor(() => {
    expect(tierOptions()[0]).toBe("By age (Navigator)");
  });
  choose("Tier", "Navigator");
  await waitFor(() => {
    expect(chosenTier()).toBe("Navigator");
  });

  giveBirthDate("");
  await waitFor(() => {
    expect(tierOptions()[0]).toBe(UNKNOWN_AGE);
  });
  expect(chosenTier()).toBe("Navigator");

  giveBirthDate(YOUNG);
  await waitFor(() => {
    expect(tierOptions()[0]).toBe("By age (Starter)");
  });
  expect(chosenTier()).toBe("Navigator");
});

test("SCREEN-032 a date is saved when the parent leaves the field, and not while they type", async () => {
  await household();
  giveBirthDate(YOUNG);
  await waitFor(() => {
    expect(tierOptions()[0]).toBe("By age (Starter)");
  });
  expect(tierOptions()).toHaveLength(4);
  choose("Tier", "Navigator");
  const section = screen.getByRole("main");
  await waitFor(() => {
    expect(section.textContent).toContain(asked);
  });

  // A browser gives an empty value while a part of the date is erased, and then a date for each digit.
  enter("Birth date", "");
  enter("Birth date", YOUNG.replace("-01-01", "-01-02"));
  await settled();
  expect(tierOptions()).toHaveLength(4);
  giveBirthDate(YOUNG.replace("-01-01", "-01-12"));
  await settled();

  expect(reader().getByLabelText<HTMLInputElement>("Birth date").value).toBe(YOUNG.replace("-01-01", "-01-12"));
  expect(reader().getByLabelText<HTMLSelectElement>("Tier").value).toBe("navigator");
});

test("SCREEN-032 a date that is left incomplete changes nothing", async () => {
  await household();
  giveBirthDate(YOUNG);
  await waitFor(() => {
    expect(tierOptions()[0]).toBe("By age (Starter)");
  });
  const field = reader().getByLabelText<HTMLInputElement>("Birth date");

  enter("Birth date", "");
  Object.defineProperty(field, "validity", { value: { badInput: true } });
  fireEvent.blur(field);
  await settled();

  expect(field.value).toBe(YOUNG);
  expect(tierOptions()).toHaveLength(4);
});

test("SCREEN-032 a year that is still being typed is not sent", async () => {
  await household();

  giveBirthDate("0002-01-01");
  await settled();

  expect(said().alerts).toEqual([]);
});

test.each([
  [
    "a refusal",
    (server: FakeCoreServer) => {
      server.rejectNextTier("birth_date_out_of_range");
    },
    "That birth date cannot be right. Check it.",
  ],
  [
    "an outage",
    (server: FakeCoreServer) => {
      server.goDown();
    },
    "The app cannot reach its server. Wait a moment and try again.",
  ],
] as const)("SCREEN-032 %s keeps what the core server holds", async (_name, arrange, message) => {
  const server = await household();
  arrange(server);

  giveBirthDate(YOUNG);

  await waitFor(() => {
    expect(said().alerts).toEqual([message]);
  });
  expect(reader().getByLabelText<HTMLInputElement>("Birth date").value).toBe("");
  expect(chosenTier()).toBe(UNKNOWN_AGE);
});

test("SCREEN-031 the field stays while a reader clears it, also where the tier stops asking a summary", async () => {
  const given: Account = { ...young, tier: "explorer", birthDate: YOUNG, tierByAge: "starter", givenTier: "explorer" };
  const made = await deviceAfterReading(given);
  enter(summaryLabel, "A fox outwits a crow.");

  // A parent takes the given tier away on another device, which leaves the tier of the age.
  made.server.holdSignIn(parent);
  await made.server.setTier(young.id, { birthDate: YOUNG });
  made.server.holdSignIn(young);
  await made.logic.wake();
  await waitFor(() => {
    expect(screen.getByRole("main").textContent).toContain(optional);
  });
  enter(summaryLabel, "");
  await settled();

  expect(screen.getByLabelText(summaryLabel)).toBeDefined();
  expect(screen.getByRole("heading", { name: "What did you read?" })).toBeDefined();
});
