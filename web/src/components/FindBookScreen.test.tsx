import { screen, waitFor, within } from "@testing-library/preact";
import { expect, test, vi } from "vitest";

import { choose, deviceOfBookworm, enter, follow, heading, openFindBook, press, said, submitIsHandled, valueOf } from "../test/app";

const searchLabel = "Which book are you reading?";

/** The addresses of the pictures in the part of the page that has this name. */
function covers(region: HTMLElement = document.body): (string | null)[] {
  return Array.from(region.querySelectorAll("img")).map((image) => image.getAttribute("src"));
}

async function findFoxes(): Promise<void> {
  await deviceOfBookworm();
  await openFindBook();
  enter(searchLabel, "fox");
  press("Find book");
  await screen.findByRole("button", { name: "Choose The Fox and the Crow by Aesop" });
}

test("the screen has a way back, one field with its hint, and a link to type the book in", async () => {
  await deviceOfBookworm();
  await openFindBook();

  expect(screen.getByRole("button", { name: "Back" })).toBeDefined();
  expect(
    screen.getByRole("textbox", {
      name: searchLabel,
      description: "Type the title of the book, or its ISBN number.",
    }),
  ).toBeDefined();
  expect(screen.getByRole("link", { name: "Type it in yourself" }).getAttribute("href")).toBe("/books/new");
  expect(screen.queryByLabelText("Title")).toBeNull();
  expect(submitIsHandled("Find your book")).toBe(true);
});

test("a reader who types the book in goes to the form", async () => {
  await deviceOfBookworm();
  await openFindBook();

  follow("Type it in yourself");

  expect(await heading("Check your book")).toBeDefined();
});

test("SCREEN-006 a reader finds a book and sees its candidates with their covers, titles and authors", async () => {
  await findFoxes();

  const candidates = screen.getByRole("list", { name: "Books that the app found" });
  expect(candidates.textContent).toBe(
    "The Fox and the CrowAesopEnglishChooseThe Fox and the CrowJean de La FontaineFrenchChoose",
  );
  expect(covers(candidates)).toEqual(["/api/catalogue-covers/8461797"]);
  expect(screen.getByRole("button", { name: "Choose The Fox and the Crow by Jean de La Fontaine" })).toBeDefined();
});

test("a search without a match tells the reader to type the book in", async () => {
  await deviceOfBookworm();
  await openFindBook();
  enter(searchLabel, "a book that nobody wrote");

  press("Find book");

  await waitFor(() => {
    expect(said().alerts).toEqual(['The app found no such book. Choose "Type it in yourself" and fill in what you know.']);
  });
});

test("an outage of the catalogue tells the reader to type the book in", async () => {
  await deviceOfBookworm();
  await openFindBook();
  enter(searchLabel, "outage");

  press("Find book");

  await waitFor(() => {
    expect(said().alerts).toEqual(['The app cannot find books right now. Choose "Type it in yourself".']);
  });
});

test("a search that the core server does not answer says so and keeps the text", async () => {
  const { server } = await deviceOfBookworm();
  await openFindBook();
  enter(searchLabel, "fox");
  server.goDown();

  press("Find book");

  await waitFor(() => {
    expect(said().alerts).toEqual(["The app cannot reach its server. Wait a moment and try again."]);
  });
  expect(valueOf(searchLabel)).toBe("fox");
  expect(server.searches).toEqual([]);
});

test("a search says on its button that it waits for its answer, and that the button is not available", async () => {
  const { server } = await deviceOfBookworm();
  await openFindBook();
  enter(searchLabel, "fox");
  expect(screen.getByRole("button", { name: "Find book" }).getAttribute("aria-disabled")).toBe("false");
  server.pause();

  press("Find book");

  await waitFor(() => {
    expect(screen.getByRole("button", { name: "Finding the book…" }).getAttribute("aria-disabled")).toBe("true");
  });
  server.resume();
  expect(await screen.findByRole("button", { name: "Find book" })).toBeDefined();
});

test("a blank search is told with the message of the core server", async () => {
  await deviceOfBookworm();
  await openFindBook();

  press("Find book");

  await waitFor(() => {
    expect(said().alerts).toEqual(["Type the title of the book, or its ISBN number."]);
  });
});

test("SCREEN-016 the picker offers any language and the book languages by name, and a choice searches again", async () => {
  const { server } = await deviceOfBookworm();
  await openFindBook();
  enter(searchLabel, "fox");
  press("Find book");
  await screen.findByRole("button", { name: "Choose The Fox and the Crow by Aesop" });

  const options = screen.getAllByRole("option").map((option) => option.textContent);
  choose("Language", "French");

  expect(options).toEqual(["Any language", "English", "French", "German"]);
  await waitFor(() => {
    expect(screen.queryByRole("button", { name: "Choose The Fox and the Crow by Aesop" })).toBeNull();
    expect(screen.getByRole("button", { name: "Choose The Fox and the Crow by Jean de La Fontaine" })).toBeDefined();
  });
  expect(server.searchRequests.at(-1)).toEqual({ text: "fox", language: "fr", page: 1 });
});

test("SCREEN-017 the authors of the candidates are chips, and a pressed chip searches by that author only", async () => {
  const { server } = await deviceOfBookworm();
  await openFindBook();
  enter(searchLabel, "fox");
  press("Find book");
  await screen.findByRole("button", { name: "Choose The Fox and the Crow by Aesop" });
  const chips = within(screen.getByRole("group", { name: "Authors of these books" }));
  expect(chips.getAllByRole("button").map((chip) => [chip.textContent, chip.getAttribute("aria-pressed")])).toEqual([
    ["Aesop", "false"],
    ["Jean de La Fontaine", "false"],
  ]);

  press("Aesop");

  await waitFor(() => {
    expect(chips.getAllByRole("button").map((chip) => chip.getAttribute("aria-pressed"))).toEqual(["true"]);
  });
  expect(server.searchRequests.at(-1)).toEqual({ text: "fox", author: "Aesop", page: 1 });
  await screen.findByRole("button", { name: "Choose The Fox and the Crow by Aesop" });
  expect(screen.queryByRole("button", { name: "Choose The Fox and the Crow by Jean de La Fontaine" })).toBeNull();
});

test("SCREEN-018 'More books' shows only while a next page exists, and pressing it adds the next candidates", async () => {
  await deviceOfBookworm();
  await openFindBook();
  enter(searchLabel, "fox");
  press("Find book");
  await screen.findByRole("button", { name: "Choose The Fox and the Crow by Aesop" });
  expect(screen.queryByRole("button", { name: "More books" })).toBeNull();

  enter(searchLabel, "tale");
  press("Find book");
  await screen.findByRole("button", { name: "More books" });
  const list = (): HTMLElement => screen.getByRole("list", { name: "Books that the app found" });
  expect(within(list()).getAllByRole("listitem")).toHaveLength(5);
  press("More books");

  await waitFor(() => {
    expect(within(list()).getAllByRole("listitem")).toHaveLength(10);
  });
  press("More books");
  await waitFor(() => {
    expect(within(list()).getAllByRole("listitem")).toHaveLength(12);
  });
  expect(screen.queryByRole("button", { name: "More books" })).toBeNull();
});

type Entries = { isIntersecting: boolean }[];

/** An observer that, like a real one, sends a first notification when it starts to observe, and one for each later change. */
function stubObserver(visible: { now: boolean }): { readonly made: () => number; readonly notify: (now: boolean) => void } {
  const callbacks: ((entries: Entries) => void)[] = [];
  vi.stubGlobal(
    "IntersectionObserver",
    class {
      readonly #callback: (entries: Entries) => void;
      constructor(callback: (entries: Entries) => void) {
        this.#callback = callback;
        callbacks.push(callback);
      }
      observe = vi.fn(() => {
        this.#callback([{ isIntersecting: visible.now }]);
      });
      disconnect = vi.fn();
    },
  );
  return {
    made: () => callbacks.length,
    notify: (now) => {
      visible.now = now;
      callbacks.at(-1)?.([{ isIntersecting: now }]);
    },
  };
}

const listOfCandidates = (): HTMLElement => screen.getByRole("list", { name: "Books that the app found" });

test("SCREEN-018 the next page loads by itself when 'More books' scrolls into view", async () => {
  const observer = stubObserver({ now: false });
  try {
    await deviceOfBookworm();
    await openFindBook();
    enter(searchLabel, "tale");
    press("Find book");
    await screen.findByRole("button", { name: "More books" });
    expect(within(listOfCandidates()).getAllByRole("listitem")).toHaveLength(5);

    observer.notify(true);

    await waitFor(() => {
      expect(within(listOfCandidates()).getAllByRole("listitem")).toHaveLength(10);
    });
  } finally {
    vi.unstubAllGlobals();
  }
});

test("SCREEN-018 a page that failed waits for a press, even while the button stays in view", async () => {
  const observer = stubObserver({ now: false });
  try {
    const { server } = await deviceOfBookworm();
    await openFindBook();
    enter(searchLabel, "tale");
    press("Find book");
    await screen.findByRole("button", { name: "More books" });
    server.goDown();

    observer.notify(true);

    await waitFor(() => {
      expect(said().alerts).toHaveLength(1);
    });
    const asked = server.searchRequests.length;
    enter(searchLabel, "tales");
    await settledScreen();
    expect(server.searchRequests).toHaveLength(asked);
    expect(observer.made()).toBe(1);
  } finally {
    vi.unstubAllGlobals();
  }
});

test("SCREEN-018 typing in the field loads no page", async () => {
  const observer = stubObserver({ now: true });
  try {
    const { server } = await deviceOfBookworm();
    await openFindBook();
    enter(searchLabel, "tale");
    press("Find book");
    await waitFor(() => {
      expect(within(listOfCandidates()).getAllByRole("listitem")).toHaveLength(10);
    });
    const asked = server.searchRequests.length;

    enter(searchLabel, "tales");
    enter(searchLabel, "tales of");
    await settledScreen();

    expect(server.searchRequests).toHaveLength(asked);
    expect(observer.made()).toBe(1);
  } finally {
    vi.unstubAllGlobals();
  }
});

/** Lets the pending answers and the renders come in. */
async function settledScreen(): Promise<void> {
  await new Promise((resolve) => setTimeout(resolve, 20));
}
