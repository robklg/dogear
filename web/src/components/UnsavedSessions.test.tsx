import { render, screen, waitFor, within } from "@testing-library/preact";
import { expect, test } from "vitest";

import { createLogic, type Account } from "../logic";
import { knownLanguage } from "../mock/language";
import {
  bookworm,
  deviceOfBookworm,
  enter,
  fox,
  heading,
  press,
  pressWithFocus,
  startReading,
  stopReading,
  valueOf,
  type Device,
  type OpenApp,
} from "../test/app";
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
import { App } from "./App";

const minutes = 60_000;
const summaryLabel = "Say in your own words what happened.";
const summary = "A fox outwits a crow.";
const question = "Discard this reading session? Its time, summary and unsent photos are gone for good.";

async function readAndHandIn({ clock }: Device): Promise<void> {
  await startReading();
  clock.advance(20 * minutes);
  await stopReading();
  enter(summaryLabel, summary);
  press("Hand in");
  await heading("Well done!");
}

function list(): HTMLElement | null {
  return screen.queryByRole("region", { name: "Not saved yet" });
}

/** The books screen of a device on which the core server refused a reading session. */
async function booksAfterRefusal(): Promise<Device & OpenApp> {
  const made = await deviceOfBookworm();
  made.server.rejectNext("start", "reading_session_conflict");
  await readAndHandIn(made);
  press("Done");
  await heading("Books");
  await waitFor(() => {
    expect(list()).not.toBeNull();
  });
  return made;
}

test("SCREEN-027 a reading session that the core server saves is not listed", async () => {
  const made = await deviceOfBookworm();
  await readAndHandIn(made);
  press("Done");
  await heading("Books");

  expect(list()).toBeNull();
});

test("SCREEN-027 a reading session that waits is listed with its book, time, summary and reason, also after a reload", async () => {
  const made = await deviceOfBookworm();
  made.server.leaveUnanswered("00000000-0000-4000-8000-000000000001");
  await readAndHandIn(made);
  press("Done");
  await heading("Books");
  made.close();
  await made.open();
  await heading("Books");

  await waitFor(() => {
    expect(list()).not.toBeNull();
  });
  const text = list()?.textContent;
  expect(text).toContain("The Fox and the Crow");
  expect(text).toContain("You read for 20 minutes.");
  expect(text).toContain(summary);
  expect(text).toContain("The app cannot reach its server. It keeps trying.");
  // Nothing is wrong with the work, so there is nothing to decide.
  expect(within(list() ?? document.body).queryAllByRole("button")).toEqual([]);
});

test("SCREEN-027 a refused reading session is sent again on demand", async () => {
  const { server } = await booksAfterRefusal();

  press("Try again");

  await waitFor(() => {
    expect(server.received.map(({ kind }) => kind)).toEqual(["start", "stop", "summary"]);
  });
  expect(list()).toBeNull();
});

test("SCREEN-027 a reading session is discarded only after the warning, which takes the focus", async () => {
  await booksAfterRefusal();

  press("Discard");
  await waitFor(() => {
    expect(document.activeElement?.textContent).toBe(question);
  });
  press("Keep it");
  await waitFor(() => {
    expect(list()?.textContent).not.toContain(question);
  });
  expect(list()).not.toBeNull();

  press("Discard");
  pressWithFocus(await screen.findByRole("button", { name: "Yes, discard it" }));

  await waitFor(() => {
    expect(list()).toBeNull();
  });
  expect(document.activeElement).toBe(await heading("Books"));
});

test("SCREEN-027 a refused summary of an earlier reading session can be changed and handed in", async () => {
  const made = await deviceOfBookworm();
  const { server, logic } = made;
  server.goDown();
  await readAndHandIn(made);
  press("Done");
  await heading("Books");
  await startReading();
  server.comeUp();
  server.rejectNext("summary", "summary_too_long");
  await logic.wake();
  await stopReading();
  enter(summaryLabel, "The crow learns.");
  press("Hand in");
  await heading("Well done!");
  press("Done");
  await heading("Books");

  press("Change your summary");
  await heading("What did you read?");
  expect(valueOf(summaryLabel)).toBe(summary);
  enter(summaryLabel, "A fox wins.");
  press("Hand in");
  await heading("Well done!");

  await waitFor(() => {
    expect(server.received.at(-1)).toMatchObject({ kind: "summary", content: { text: "A fox wins." } });
  });
});

test("SCREEN-027 a household that lost its books still lists what is not saved", async () => {
  const made = await deviceOfBookworm();
  made.server.leaveUnanswered("00000000-0000-4000-8000-000000000001");
  await readAndHandIn(made);
  press("Done");
  await heading("Books");
  made.close();
  made.server.loseBooks();
  await made.open();

  await screen.findByRole("button", { name: "Add your book" });
  await waitFor(() => {
    expect(list()?.textContent).toContain(summary);
  });
});

const parent: Account = { ...bookworm, id: "00000000-0000-4000-8000-00000000000c", name: "Storyteller", role: "parent" };
const elsewhere: Account = { ...bookworm, id: "00000000-0000-4000-8000-00000000000e", name: "Sprout" };

/** A parent's device, with the storage in reach, so that a test can leave on it what an earlier version stored. */
function parentDevice() {
  const server = fakeCoreServer([parent], [fox]);
  const storage = fakeStorage();
  const clock = fakeClock();
  const newId = fakeUuidSource();
  const history = fakeHistory("/");
  const photoStore = fakePhotoStore();
  const coverStore = fakeCoverStore();
  let starts = 0;
  const counting = {
    ...server,
    startReadingSession: async (...input: Parameters<typeof server.startReadingSession>) => {
      starts += 1;
      return server.startReadingSession(...input);
    },
  };
  server.holdSignIn(parent);
  return {
    server,
    storage,
    clock,
    starts: () => starts,
    open: async () => {
      const logic = createLogic({
        api: counting,
        covers: fakeCovers,
        photos: fakePhotoScaler(),
        photoStore,
        coverStore,
        coverPixels: fakeCoverPixels(),
        storage,
        history,
        clock,
        scheduler: fakeScheduler(),
        newId,
        bookLanguage: knownLanguage("en"),
        reload: () => undefined,
      });
      const stopFollowing = history.onMove(logic.navigation.follow);
      const { unmount } = render(<App logic={logic} />);
      await logic.wake();
      await settled();
      return {
        logic,
        close: () => {
          stopFollowing();
          unmount();
        },
      };
    },
  };
}

type ParentDevice = ReturnType<typeof parentDevice>;

/** The stored refusal of the start of the only reading session of the parent, as an earlier version wrote it. */
function refusedAsNotOwned({ storage }: ParentDevice): void {
  const key = `dogear.reading.v2.${parent.id}`;
  const record = JSON.parse(storage.getItem(key) ?? "null") as { sessions: Record<string, unknown>[] };
  const refusal = { step: "start", code: "book_not_owned", final: true, dismissed: false };
  storage.setItem(key, JSON.stringify({ ...record, sessions: record.sessions.map((held) => ({ ...held, refusal })) }));
}

/** A reading session in the fox that the core server never got: handed in, or left unfinished. */
async function recordedOffline(made: ParentDevice, end: "hand in" | "finish later"): Promise<void> {
  const { close } = await made.open();
  await screen.findByRole("button", { name: `Open ${fox.title}` });
  made.server.goDown();
  await startReading();
  made.clock.advance(20 * minutes);
  await stopReading();
  enter(summaryLabel, summary);
  if (end === "hand in") {
    press("Hand in");
    await heading("Well done!");
    press("Done");
  } else {
    press("Finish later");
  }
  await heading("Books");
  close();
}

test.each(["hand in", "finish later"] as const)(
  "SCREEN-027 a start in a book that is not the account's any more can be discarded (%s)",
  async (end) => {
    const made = parentDevice();
    await recordedOffline(made, end);
    refusedAsNotOwned(made);
    made.server.giveBook(fox.id, elsewhere);
    made.server.comeUp();

    const { close } = await made.open();

    await waitFor(() => {
      expect(list()?.textContent).toContain(summary);
    });
    expect(made.starts()).toBeGreaterThan(0);
    const listed = within(list() ?? document.body);
    expect(listed.queryByRole("button", { name: "Try again" })).toBeNull();
    press("Discard");
    press("Yes, discard it");
    await waitFor(() => {
      expect(list()).toBeNull();
    });
    close();
    const before = made.starts();
    await made.open();
    expect(list()).toBeNull();
    expect(made.starts()).toBe(before);
  },
);

test("SCREEN-027 a refusal of an earlier version is sent again, and a book of the account takes it", async () => {
  const made = parentDevice();
  await recordedOffline(made, "hand in");
  refusedAsNotOwned(made);
  made.server.comeUp();

  await made.open();

  await waitFor(() => {
    expect(made.server.received.map(({ kind }) => kind)).toContain("summary");
  });
  expect(list()).toBeNull();
});

test("SCREEN-027 a start in an unknown book keeps its discard while the core server is out of reach", async () => {
  const made = parentDevice();
  await recordedOffline(made, "hand in");
  made.server.giveBook(fox.id, elsewhere);
  made.server.comeUp();
  const { logic } = await made.open();
  await waitFor(() => {
    expect(list()).not.toBeNull();
  });

  made.server.goDown();
  await logic.wake();

  await waitFor(() => {
    expect(list()?.textContent).toContain("The app cannot reach its server. It keeps trying.");
  });
  expect(within(list() ?? document.body).getByRole("button", { name: "Discard" })).toBeDefined();
});
