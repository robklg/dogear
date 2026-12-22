import { fireEvent, screen, waitFor, within } from "@testing-library/preact";
import { afterEach, expect, test, vi } from "vitest";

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

type Opening = (constraints: MediaStreamConstraints) => Promise<{ getTracks: () => { stop: () => void }[] }>;

interface Camera {
  readonly opened: ReturnType<typeof vi.fn<Opening>>;
  /** How often a track was stopped. */
  readonly stopped: () => number;
}

const originalGetContext: unknown = Reflect.get(HTMLCanvasElement.prototype, "getContext");

afterEach(() => {
  Reflect.deleteProperty(navigator, "mediaDevices");
  Reflect.set(HTMLCanvasElement.prototype, "getContext", originalGetContext);
  vi.restoreAllMocks();
});

/** A device whose camera gives a stream, or refuses to, and whose canvas draws and writes a JPEG. */
function stubCamera(refusal?: string): Camera {
  let stopped = 0;
  const opened = vi.fn<Opening>(async () => {
    if (refusal !== undefined) {
      return Promise.reject(new DOMException("The person said no.", refusal));
    }
    return Promise.resolve({
      getTracks: () => [
        {
          stop: () => {
            stopped += 1;
          },
        },
      ],
    });
  });
  Object.defineProperty(navigator, "mediaDevices", { configurable: true, value: { getUserMedia: opened } });
  Reflect.set(HTMLCanvasElement.prototype, "getContext", () => ({ drawImage: () => undefined }));
  vi.spyOn(HTMLCanvasElement.prototype, "toBlob").mockImplementation((callback) => {
    callback(new Blob(["a frame"], { type: "image/jpeg" }));
  });
  return { opened, stopped: () => stopped };
}

const cameraLabel = "What the camera sees";

test("SCREEN-019 a reader opens the viewfinder, which shows what the camera sees, and closes it", async () => {
  const camera = stubCamera();
  await deviceOfBookworm();
  await openFindBook();
  expect(screen.queryByLabelText(cameraLabel)).toBeNull();

  press("Photo of the cover");

  expect(await screen.findByLabelText(cameraLabel)).toBeDefined();
  expect(camera.opened).toHaveBeenCalledWith({ video: { facingMode: "environment" } });
  expect(screen.getByRole("button", { name: "Take photo" })).toBeDefined();
  press("Close");
  expect(screen.queryByLabelText(cameraLabel)).toBeNull();
  expect(camera.stopped()).toBe(1);
  expect(screen.getByRole("button", { name: "Photo of the cover" })).toBeDefined();
});

test("SCREEN-019 a photo that a reader takes fills the search and runs it, and the camera stops", async () => {
  const camera = stubCamera();
  const { server } = await deviceOfBookworm();
  await openFindBook();
  press("Photo of the cover");
  await screen.findByLabelText(cameraLabel);

  press("Take photo");

  expect(await screen.findByRole("button", { name: "Choose A Tale of 2 Owls by Anna Tale" })).toBeDefined();
  expect(valueOf(searchLabel)).toBe("A Tale of 2 Owls");
  expect(screen.getByRole("button", { name: "Anna Tale", pressed: true })).toBeDefined();
  expect(server.recognisedPhotos).toHaveLength(1);
  expect(camera.stopped()).toBe(1);
  expect(screen.queryByLabelText(cameraLabel)).toBeNull();
});

test("SCREEN-019 a reader who leaves the screen while the camera shows stops the camera", async () => {
  const camera = stubCamera();
  const app = await deviceOfBookworm();
  await openFindBook();
  press("Photo of the cover");
  await screen.findByLabelText(cameraLabel);

  app.close();

  expect(camera.stopped()).toBe(1);
});

test("SCREEN-019 a reader who closes the camera before it has started leaves it stopped when it arrives", async () => {
  const camera = stubCamera();
  await deviceOfBookworm();
  await openFindBook();

  press("Photo of the cover");
  press("Close");
  await waitFor(() => {
    expect(camera.stopped()).toBe(1);
  });

  expect(screen.queryByLabelText(cameraLabel)).toBeNull();
});

test("SCREEN-019 while a photo is read, the screen says so", async () => {
  stubCamera();
  const { server } = await deviceOfBookworm();
  await openFindBook();
  press("Photo of the cover");
  await screen.findByLabelText(cameraLabel);
  server.pause();

  press("Take photo");

  await waitFor(() => {
    expect(said().statuses).toEqual(["Reading the book…"]);
  });
  server.resume();
  await screen.findByRole("button", { name: "Choose A Tale of 2 Owls by Anna Tale" });
  expect(said().statuses).toEqual([]);
});

test("SCREEN-019 without a camera, a reader chooses a photo, and it is read", async () => {
  const { server } = await deviceOfBookworm();
  await openFindBook();

  press("Photo of the cover");

  const input = await screen.findByLabelText<HTMLInputElement>("Choose a photo");
  expect(input.type).toBe("file");
  expect(input.accept).toBe("image/*");
  expect(input.hasAttribute("capture")).toBe(false);
  expect(screen.queryByLabelText(cameraLabel)).toBeNull();
  fireEvent.change(input, { target: { files: [new File(["a photo"], "cover.jpg", { type: "image/jpeg" })] } });

  expect(await screen.findByRole("button", { name: "Choose A Tale of 2 Owls by Anna Tale" })).toBeDefined();
  expect(server.recognisedPhotos).toHaveLength(1);
  expect(screen.queryByLabelText("Choose a photo")).toBeNull();
});

test("SCREEN-019 a camera that the reader refuses gives way to the choice of a photo, and the camera is not left on", async () => {
  const camera = stubCamera("NotAllowedError");
  await deviceOfBookworm();
  await openFindBook();

  press("Photo of the cover");

  const input = await screen.findByLabelText("Choose a photo");
  const hint = document.getElementById(input.getAttribute("aria-describedby") ?? "");
  expect(hint?.textContent).toBe("The camera is not available. Choose a photo of the cover instead.");
  expect(camera.stopped()).toBe(0);
  press("Close");
  expect(screen.queryByLabelText("Choose a photo")).toBeNull();
});

test("SCREEN-019 a photo that cannot be read as an image is told, and the field keeps its text", async () => {
  await deviceOfBookworm();
  await openFindBook();
  enter(searchLabel, "my own words");
  press("Photo of the cover");
  const input = await screen.findByLabelText("Choose a photo");

  fireEvent.change(input, { target: { files: [new File(["text"], "notes.txt", { type: "text/plain" })] } });

  await waitFor(() => {
    expect(said().alerts).toEqual(["The app cannot read that photo. Take it again, or choose another one."]);
  });
  expect(valueOf(searchLabel)).toBe("my own words");
});

test("SCREEN-019 a camera that gives no frame gives way to the choice of a photo", async () => {
  const camera = stubCamera();
  Reflect.set(HTMLCanvasElement.prototype, "getContext", () => null);
  await deviceOfBookworm();
  await openFindBook();
  press("Photo of the cover");
  await screen.findByLabelText(cameraLabel);

  press("Take photo");

  expect(await screen.findByLabelText("Choose a photo")).toBeDefined();
  expect(camera.stopped()).toBe(1);
});

test("SCREEN-020 a search that finds nothing shows the title of the split and the author as a pressed chip", async () => {
  const { server } = await deviceOfBookworm();
  await openFindBook();
  enter(searchLabel, "A Tale of 2 Owls by Anna Tale");

  press("Find book");

  expect(await screen.findByRole("button", { name: "Choose A Tale of 2 Owls by Anna Tale" })).toBeDefined();
  expect(valueOf(searchLabel)).toBe("A Tale of 2 Owls");
  expect(screen.getByRole("button", { name: "Anna Tale", pressed: true })).toBeDefined();
  expect(server.recognisedTexts).toEqual(["A Tale of 2 Owls by Anna Tale"]);
  expect(said().alerts).toEqual([]);
});
