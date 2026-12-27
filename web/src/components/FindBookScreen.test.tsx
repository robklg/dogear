import { act, fireEvent, screen, waitFor, within } from "@testing-library/preact";
import { afterEach, expect, test, vi } from "vitest";

import { deviceOfBookworm, enter, follow, heading, openFindBook, press, said, submitIsHandled, valueOf } from "../test/app";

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
    "The Fox and the CrowAesopEnglishAthenaeum · 2012ChooseThe Fox and the CrowJean de La FontaineFrench1668Choose",
  );
  expect(covers(candidates)).toEqual(["/api/catalogue-covers/8461797"]);
  expect(screen.getByRole("button", { name: "Choose The Fox and the Crow by Jean de La Fontaine" })).toBeDefined();
});

test("SCREEN-006 a candidate row shows the publisher and the year, or the one that is known, or neither", async () => {
  await findFoxes();
  const [aesop, fontaine] = within(screen.getByRole("list", { name: "Books that the app found" })).getAllByRole("listitem");
  expect(aesop?.textContent).toContain("Athenaeum · 2012");
  expect(fontaine?.textContent).toContain("1668");
  expect(fontaine?.textContent).not.toContain("·");

  enter(searchLabel, "hare");
  press("Find book");
  const hare = await screen.findByRole("button", { name: "Choose The Tortoise and the Hare by Aesop" });
  expect(hare.closest("li")?.textContent).toBe("The Tortoise and the HareAesopEnglishChoose");
});

test("SCREEN-024 a tap on the cover of a candidate shows it across the screen, and the close button, Escape and the backdrop close it", async () => {
  await findFoxes();
  const coverButton = screen.getByRole("button", { name: "Show the cover of The Fox and the Crow" });

  // A modal dialog keeps the focus inside it and the page behind it out of reach.
  const modal = vi.spyOn(HTMLDialogElement.prototype, "showModal");
  press("Show the cover of The Fox and the Crow");
  const dialog = screen.getByRole("dialog", { name: "Cover of The Fox and the Crow" });
  expect(modal).toHaveBeenCalledOnce();
  expect(dialog.tagName).toBe("DIALOG");
  expect(covers(dialog)).toEqual(["/api/catalogue-covers/8461797"]);
  expect(document.activeElement).toBe(within(dialog).getByRole("button", { name: "Close" }));

  press("Close");
  expect(screen.queryByRole("dialog")).toBeNull();
  expect(document.activeElement).toBe(coverButton);

  press("Show the cover of The Fox and the Crow");
  fireEvent.keyDown(document, { key: "Escape" });
  expect(screen.queryByRole("dialog")).toBeNull();
  expect(document.activeElement).toBe(coverButton);

  press("Show the cover of The Fox and the Crow");
  fireEvent.click(screen.getByRole("dialog"));
  expect(screen.queryByRole("dialog")).toBeNull();
  expect(document.activeElement).toBe(coverButton);
});

test("SCREEN-024 a tap on the cover does not choose the candidate, and the choose button still does", async () => {
  await findFoxes();

  press("Show the cover of The Fox and the Crow");
  press("Close");
  expect(screen.queryByRole("heading", { name: "Check your book" })).toBeNull();

  press("Choose The Fox and the Crow by Aesop");
  expect(await heading("Check your book")).toBeDefined();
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

test("SCREEN-016 the language chips are any language and the flags of the book languages, named by language, and a tap searches again", async () => {
  const { server } = await deviceOfBookworm();
  await openFindBook();
  enter(searchLabel, "fox");
  press("Find book");
  await screen.findByRole("button", { name: "Choose The Fox and the Crow by Aesop" });

  const chips = within(screen.getByRole("group", { name: "Language" }));
  expect(chips.getAllByRole("button").map((chip) => [chip.getAttribute("aria-label") ?? chip.textContent, chip.textContent])).toEqual([
    ["Any language", "Any language"],
    ["English", "🇺🇸"],
    ["French", "🇫🇷"],
    ["German", "🇩🇪"],
  ]);
  expect(chips.getByRole("button", { name: "French" }).getAttribute("title")).toBe("French");
  press("French");

  await waitFor(() => {
    expect(screen.queryByRole("button", { name: "Choose The Fox and the Crow by Aesop" })).toBeNull();
    expect(screen.getByRole("button", { name: "Choose The Fox and the Crow by Jean de La Fontaine" })).toBeDefined();
  });
  expect(chips.getByRole("button", { name: "French" }).getAttribute("aria-pressed")).toBe("true");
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

/** The width of the first frame that the stubbed video shows; 0 until the video has a frame. */
let frameSize = 640;

afterEach(() => {
  Reflect.deleteProperty(HTMLVideoElement.prototype, "videoWidth");
  Reflect.deleteProperty(HTMLVideoElement.prototype, "videoHeight");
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
  frameSize = 640;
  Object.defineProperty(HTMLVideoElement.prototype, "videoWidth", { configurable: true, get: () => frameSize });
  Object.defineProperty(HTMLVideoElement.prototype, "videoHeight", { configurable: true, get: () => frameSize });
  Reflect.set(HTMLCanvasElement.prototype, "getContext", () => ({ drawImage: () => undefined }));
  vi.spyOn(HTMLCanvasElement.prototype, "toBlob").mockImplementation((callback) => {
    callback(new Blob(["a frame"], { type: "image/jpeg" }));
  });
  return { opened, stopped: () => stopped };
}

const cameraLabel = "What the camera sees";

/** The video shows its first frame. */
async function firstFrame(): Promise<void> {
  fireEvent.loadedData(await screen.findByLabelText(cameraLabel));
}

test("SCREEN-019 a reader opens the viewfinder, which shows what the camera sees, and closes it", async () => {
  const camera = stubCamera();
  await deviceOfBookworm();
  await openFindBook();
  expect(screen.queryByLabelText(cameraLabel)).toBeNull();

  press("Photo of the cover");

  expect(await screen.findByLabelText(cameraLabel)).toBeDefined();
  expect(camera.opened).toHaveBeenCalledWith({
    video: { facingMode: "environment", width: { ideal: 4096 }, height: { ideal: 4096 } },
  });
  expect(screen.getByRole("button", { name: "Take photo" })).toBeDefined();
  press("Close camera");
  expect(screen.queryByLabelText(cameraLabel)).toBeNull();
  expect(camera.stopped()).toBe(1);
  expect(screen.getByRole("button", { name: "Photo of the cover" })).toBeDefined();
});

test("SCREEN-019 the open camera shows only the picture, and the primary action takes the photo", async () => {
  const camera = stubCamera();
  const { server } = await deviceOfBookworm();
  await openFindBook();
  press("Photo of the cover");
  await firstFrame();

  expect(screen.queryByRole("button", { name: "Find book" })).toBeNull();
  expect(screen.queryByLabelText(searchLabel)).toBeNull();
  expect(screen.getByRole("button", { name: "Take photo" }).className).toBe("primary");
  press("Take photo");

  expect(await screen.findByRole("button", { name: "Choose A Tale of 2 Owls by Anna Tale" })).toBeDefined();
  expect(server.recognisedPhotos).toHaveLength(1);
  expect(camera.stopped()).toBe(1);
});

test("SCREEN-019 a tap on the picture takes the photo", async () => {
  const camera = stubCamera();
  const { server } = await deviceOfBookworm();
  await openFindBook();
  press("Photo of the cover");

  await firstFrame();
  fireEvent.click(screen.getByLabelText(cameraLabel));

  expect(await screen.findByRole("button", { name: "Choose A Tale of 2 Owls by Anna Tale" })).toBeDefined();
  expect(server.recognisedPhotos).toHaveLength(1);
  expect(camera.stopped()).toBe(1);
});

test("SCREEN-019 a tap before the first frame takes no photo, and the primary action waits", async () => {
  const camera = stubCamera();
  const { server } = await deviceOfBookworm();
  await openFindBook();
  press("Photo of the cover");
  frameSize = 0;
  const video = await screen.findByLabelText(cameraLabel);

  fireEvent.click(video);
  press("Take photo");

  expect(screen.getByRole("button", { name: "Take photo" }).getAttribute("aria-disabled")).toBe("true");
  expect(screen.queryByLabelText(searchLabel)).toBeNull();
  expect(screen.getByLabelText(cameraLabel)).toBe(video);
  expect(server.recognisedPhotos).toHaveLength(0);
  expect(camera.stopped()).toBe(0);
  frameSize = 640;
  fireEvent.loadedData(video);
  press("Take photo");
  expect(await screen.findByRole("button", { name: "Choose A Tale of 2 Owls by Anna Tale" })).toBeDefined();
});

test("SCREEN-019 closing the camera restores the search", async () => {
  stubCamera();
  await deviceOfBookworm();
  await openFindBook();
  press("Photo of the cover");
  await screen.findByLabelText(cameraLabel);

  press("Close camera");

  expect(screen.getByRole("button", { name: "Find book" }).className).toBe("primary");
  expect(screen.getByLabelText(searchLabel)).toBeDefined();
});

test("SCREEN-006 a candidate with a translator names it", async () => {
  await deviceOfBookworm();
  await openFindBook();
  enter(searchLabel, "ilias");

  press("Find book");

  const candidates = await screen.findByRole("list", { name: "Books that the app found" });
  expect(candidates.textContent).toContain("translated by Carel Vosmaer");
});

test("SCREEN-021 a text that is split and finds no book offers to type it, filled with the split", async () => {
  await deviceOfBookworm();
  await openFindBook();
  enter(searchLabel, "Nobody Wrote This by Zed Nobody");

  press("Find book");
  await screen.findByRole("button", { name: "Type the book" });
  press("Type the book");

  expect(await heading("Check your book")).toBeDefined();
  expect(valueOf("Title")).toBe("Nobody Wrote This");
  expect(valueOf("Author (you can skip this)")).toBe("Zed Nobody");
});

test("SCREEN-021 a typed search that is not split offers no typed form", async () => {
  await deviceOfBookworm();
  await openFindBook();
  enter(searchLabel, "a book that nobody wrote");

  press("Find book");

  await waitFor(() => {
    expect(said().alerts).toHaveLength(1);
  });
  expect(screen.queryByRole("button", { name: "Type the book" })).toBeNull();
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
  press("Close camera");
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

test("SCAN-043 after a refusal the reader opens the camera for a cover again", async () => {
  const camera = stubCamera();
  camera.opened.mockImplementationOnce(async () => Promise.reject(new DOMException("No.", "NotAllowedError")));
  await deviceOfBookworm();
  await openFindBook();
  press("Photo of the cover");
  await screen.findByLabelText("Choose a photo");

  press("Open the camera");

  expect(await screen.findByLabelText(cameraLabel)).toBeDefined();
});

test("SCAN-043 a photo that is chosen after ten seconds without an answer closes the camera for a cover", async () => {
  const camera = stubCamera();
  let give = (): void => undefined;
  let stopped = 0;
  camera.opened.mockImplementationOnce(
    async () =>
      new Promise((resolve) => {
        give = () => {
          resolve({ getTracks: () => [{ stop: () => (stopped += 1) }] });
        };
      }),
  );
  const { server } = await deviceOfBookworm();
  await openFindBook();
  vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout"] });
  press("Photo of the cover");
  await act(async () => {
    await vi.advanceTimersByTimeAsync(10_000);
  });
  // Preact can hold the run of its effects in a faked timer. One that is dropped stops every later
  // effect of this file, so the timers that are about to run do so first.
  await act(async () => {
    await vi.advanceTimersByTimeAsync(100);
  });
  vi.useRealTimers();

  fireEvent.change(await screen.findByLabelText("Choose a photo"), {
    target: { files: [new File(["a photo"], "cover.jpg", { type: "image/jpeg" })] },
  });
  await act(async () => {
    give();
    await Promise.resolve();
  });

  await screen.findByRole("button", { name: "Choose A Tale of 2 Owls by Anna Tale" });
  expect(server.recognisedPhotos).toHaveLength(1);
  expect(stopped).toBe(1);
  expect(screen.queryByLabelText(cameraLabel)).toBeNull();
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
