import { fireEvent, render, screen, waitFor, within } from "@testing-library/preact";
import { expect, test } from "vitest";

import { createLogic, type Account } from "../logic";
import { knownLanguage } from "../mock/language";
import { bookworm, choose, device, enter, heading, press, said, startReading, stopReading, type Device, type OpenApp } from "../test/app";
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
  fakeUuidSource,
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

/** A device on which a reader of the tier has read and stopped. */
async function deviceAfterReading(account: Account): Promise<Device & OpenApp> {
  const made = device();
  made.server.holdSignIn(account);
  const app = await made.open();
  await screen.findByRole("button", { name: "Open The Fox and the Crow" });
  await startReading();
  made.clock.advance(20 * 60_000);
  await stopReading();
  return { ...made, ...app };
}

function handInButton(): HTMLButtonElement {
  return screen.getByRole<HTMLButtonElement>("button", { name: "Hand in" });
}

test.each(["starter", "explorer"] as const)(
  "SCREEN-031 a reader of the tier %s hands in without writing, and waits for no score",
  async (tier) => {
    const { server } = await deviceAfterReading({ ...young, tier });
    expect(screen.getByRole("main").textContent).toContain(optional);

    press("Hand in");
    await heading("Well done!");

    await waitFor(() => {
      expect(server.received.map((write) => write.kind)).toEqual(["start", "stop", "summary"]);
    });
    expect(server.received.at(-1)?.content).toEqual(withoutSummary);
    const text = screen.getByRole("main").textContent;
    expect(text).toContain("Your reading is saved.");
    expect(text).not.toContain("Your score");
    expect(text).not.toContain("Your summary");
  },
);

test("SCREEN-031 spaces alone are handed in without a summary", async () => {
  const { server } = await deviceAfterReading(starter);

  enter(summaryLabel, "  \n ");
  press("Hand in");
  await heading("Well done!");

  await waitFor(() => {
    expect(server.received.at(-1)?.content).toEqual(withoutSummary);
  });
});

test("SCREEN-031 a text of a reader who may leave it out is handed in as a summary", async () => {
  const { server } = await deviceAfterReading(starter);

  enter(summaryLabel, "A fox outwits a crow.");
  press("Hand in");
  await heading("Well done!");

  await waitFor(() => {
    expect(server.received.at(-1)?.content).toMatchObject({ text: "A fox outwits a crow." });
  });
  expect(screen.getByRole("main").textContent).toContain("Your summary is saved.");
});

test("SCREEN-031 a reader of the highest tier is not told that writing can be left out", async () => {
  await deviceAfterReading(bookworm);

  expect(screen.getByRole("main").textContent).not.toContain(optional);
  expect(handInButton().getAttribute("aria-disabled") ?? String(handInButton().disabled)).toBe("true");
});

test("SCREEN-031 a blank summary that was handed in during an outage is sent after a reload", async () => {
  const made = await deviceAfterReading(starter);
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
  const logic = createLogic({
    api: server,
    covers: fakeCovers,
    photos: fakePhotoScaler(),
    photoStore: fakePhotoStore(),
    coverStore: fakeCoverStore(),
    coverPixels: fakeCoverPixels(),
    storage: fakeStorage(),
    history: fakeHistory("/household"),
    clock: fakeClock(),
    scheduler: fakeScheduler(),
    newId: fakeUuidSource(),
    bookLanguage: knownLanguage("en"),
    reload: () => undefined,
  });
  render(<App logic={logic} />);
  await logic.wake();
  await heading("The household");
  await screen.findByRole("region", { name: "Bookworm" });
  return server;
}

function reader() {
  return within(screen.getByRole("region", { name: "Bookworm" }));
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

test("SCREEN-032 a reader has a birth date field, and a parent has none", async () => {
  await household();

  expect(reader().getByLabelText("Birth date")).toBeTruthy();
  expect(reader().queryByLabelText("Tier")).toBeNull();
  expect(within(screen.getByRole("region", { name: "Storyteller" })).queryByLabelText("Birth date")).toBeNull();
});

test("SCREEN-032 with a birth date the parent is offered the tiers above that of the age", async () => {
  await household();

  giveBirthDate(YOUNG);

  await waitFor(() => {
    expect(tierOptions()).toEqual(["By age (Starter)", "Explorer", "Navigator"]);
  });
  const section = screen.getByRole("region", { name: "Bookworm" });
  expect(section.textContent).toContain("A summary can be left out.");
  choose("Tier", "Navigator");
  await waitFor(() => {
    expect(section.textContent).toContain("A summary is asked after reading.");
  });
});

test("SCREEN-032 a date is saved when the parent leaves the field, and not while they type", async () => {
  await household();
  giveBirthDate(YOUNG);
  await waitFor(() => {
    expect(tierOptions()).toHaveLength(3);
  });
  choose("Tier", "Navigator");
  const section = screen.getByRole("region", { name: "Bookworm" });
  await waitFor(() => {
    expect(section.textContent).toContain("A summary is asked after reading.");
  });

  // A browser gives an empty value while a part of the date is erased, and then a date for each digit.
  enter("Birth date", "");
  enter("Birth date", YOUNG.replace("-01-01", "-01-02"));
  await settled();
  expect(tierOptions()).toHaveLength(3);
  giveBirthDate(YOUNG.replace("-01-01", "-01-12"));
  await settled();

  expect(reader().getByLabelText<HTMLInputElement>("Birth date").value).toBe(YOUNG.replace("-01-01", "-01-12"));
  expect(reader().getByLabelText<HTMLSelectElement>("Tier").value).toBe("navigator");
});

test("SCREEN-032 a date that is left incomplete changes nothing", async () => {
  await household();
  giveBirthDate(YOUNG);
  await waitFor(() => {
    expect(tierOptions()).toHaveLength(3);
  });
  const field = reader().getByLabelText<HTMLInputElement>("Birth date");

  enter("Birth date", "");
  Object.defineProperty(field, "validity", { value: { badInput: true } });
  fireEvent.blur(field);
  await settled();

  expect(field.value).toBe(YOUNG);
  expect(tierOptions()).toHaveLength(3);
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
  expect(reader().queryByLabelText("Tier")).toBeNull();
});
