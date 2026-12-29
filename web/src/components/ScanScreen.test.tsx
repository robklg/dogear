import { act, fireEvent, screen, waitFor } from "@testing-library/preact";
import { afterEach, describe, expect, test, vi } from "vitest";

import { RETRY_AFTER } from "../camera";
import { locale } from "../messages";
import {
  bookworm,
  device,
  deviceOfBookworm,
  fox,
  heading,
  openBook,
  press,
  said,
  startReading,
  type Device,
  type OpenApp,
} from "../test/app";
import { pagePhoto, settled } from "../test/fakes";

// A test that gives the device a camera takes it away again, also when it fails.
afterEach(() => {
  Reflect.deleteProperty(navigator, "mediaDevices");
  vi.restoreAllMocks();
});

/** A device on which bookworm read and stopped, so the app asks for the pages. */
async function deviceAtThePages(): Promise<Device & OpenApp> {
  const made = await deviceOfBookworm();
  await startReading();
  made.clock.advance(20 * 60_000);
  press("Stop reading");
  await heading("Show your pages");
  return made;
}

/** Choose a photo, where the test has no camera. */
async function choosePhoto(): Promise<void> {
  const input = await screen.findByLabelText("Choose a photo");
  fireEvent.change(input, { target: { files: [pagePhoto()] } });
}

/** What the thumbnails say, as assistive technology names them. */
function photos(): (string | null)[] {
  const list = screen.getByRole("list", { name: "Your photos" });
  return Array.from(list.querySelectorAll("button"), (button) => button.getAttribute("aria-label"));
}

/** What the list of the photos that failed says, on the submitted screen. */
function failures(): (string | null)[] {
  return Array.from(screen.getByRole("list", { name: "Your photos" }).querySelectorAll("p"), (p) => p.textContent);
}

/** What the thumbnails show. */
function tags(): (string | null)[] {
  return Array.from(document.querySelectorAll(".page-tag"), (tag) => tag.textContent);
}

test("SCAN-008 a reader photographs pages and goes on to the summary", async () => {
  const { server } = await deviceAtThePages();
  expect(screen.getByRole("button", { name: "Skip" })).toBeDefined();

  await choosePhoto();
  await waitFor(() => {
    expect(photos()).toEqual(["Photo 1: Page 12. 11 words."]);
  });

  expect(said().statuses).toContain("11 words so far.");
  expect(server.scans).toHaveLength(1);
  press("Done");
  expect(await heading("What did you read?")).toBeDefined();
  expect(screen.getByRole("main").textContent).toContain("You read 1 page for 20 minutes.");
});

test("SCAN-008 a reader goes on while a photo is still read, and comes back to the pages", async () => {
  const { server } = await deviceAtThePages();
  server.pause();
  await choosePhoto();

  press("Done");
  await heading("What did you read?");
  // Animated dots stand where the number of pages comes.
  expect(screen.getByRole("main").querySelector(".dots")).not.toBeNull();
  server.resume();
  await waitFor(() => {
    expect(screen.getByRole("main").textContent).toContain("You read 1 page for 20 minutes.");
  });
  expect(screen.getByRole("main").querySelector(".dots")).toBeNull();
  press("Back");

  await heading("Show your pages");
  await waitFor(() => {
    expect(photos()).toEqual(["Photo 1: Page 12. 11 words."]);
  });
});

test("SCREEN-002 a photo during an outage is told as not sent, and is sent again", async () => {
  const { server } = await deviceAtThePages();
  server.goDown();
  await choosePhoto();
  await waitFor(() => {
    expect(photos()).toEqual(["Photo 1: not sent yet."]);
  });

  server.comeUp();
  press("Photo 1: not sent yet.");
  press("Send again");

  await waitFor(() => {
    expect(photos()).toEqual(["Photo 1: Page 12. 11 words."]);
  });
});

test("a photo without a page is told, and can be removed", async () => {
  const { server } = await deviceAtThePages();
  server.rejectNextScan("page_not_recognised");
  await choosePhoto();
  await waitFor(() => {
    expect(photos()).toEqual(["Photo 1: I could not see a page. Take the photo again."]);
  });
  expect(tags()).toEqual(["!"]);

  press("Photo 1: I could not see a page. Take the photo again.");
  expect(screen.queryByRole("button", { name: "Send again" })).toBeNull();
  press("Remove");

  await waitFor(() => {
    expect(photos()).toEqual([]);
  });
});

test("SCAN-012 a tap on a thumbnail shows the photo with its page and words, and removes it", async () => {
  const { server } = await deviceAtThePages();
  await choosePhoto();
  await waitFor(() => {
    expect(tags()).toEqual(["12"]);
  });
  const thumbnail = screen.getByRole("button", { name: "Photo 1: Page 12. 11 words." });
  thumbnail.focus();

  press("Photo 1: Page 12. 11 words.");
  const details = screen.getByRole("dialog", { name: "Photo 1" });
  expect(details.querySelector("img")?.getAttribute("src")).toMatch(/^blob:/);
  expect(details.textContent).toContain("Page 12.");
  expect(details.textContent).toContain("11 words.");
  expect(document.activeElement).toBe(screen.getByRole("button", { name: "Close" }));

  press("Close");
  await waitFor(() => {
    expect(document.activeElement).toBe(thumbnail);
  });

  press("Photo 1: Page 12. 11 words.");
  press("Remove");

  await waitFor(() => {
    expect(photos()).toEqual([]);
  });
  await waitFor(() => {
    expect(document.activeElement).toBe(screen.getByRole("heading", { level: 1 }));
  });
  expect(said().statuses).not.toContain("11 words so far.");
  await waitFor(async () => {
    const [sent] = server.scans;
    const recorded = await server.getReadingSession(sent?.readingSessionId ?? "");
    expect(recorded).toMatchObject({ kind: "confirmed" });
    expect(recorded).not.toHaveProperty("data.wordsRead");
  });
});

/** Keep back each count that the screen asks for, until the returned function answers them. */
function holdCounts(server: Device["server"]): () => void {
  const recorded = server.getReadingSession;
  let answer = (): void => undefined;
  const held = new Promise<void>((resolve) => {
    answer = resolve;
  });
  server.getReadingSession = async (id) => {
    await held;
    return recorded(id);
  };
  return answer;
}

/** The thumbnail shows that its photo is being read, and tells nothing of it. */
function expectBeingRead(): HTMLElement {
  const thumbnail = screen.getByRole("button", { name: "Photo 1: reading…" });
  expect(thumbnail.querySelector(".being-read")?.textContent).toBe("Reading…");
  expect(thumbnail.querySelector(".being-read .spinner")).not.toBeNull();
  expect(thumbnail.querySelector("img")).not.toBeNull();
  expect(thumbnail.querySelector(".page-tag")).toBeNull();
  return thumbnail;
}

test("SCAN-065 a photo that is being read says so, and tells no number, word or way to take it again", async () => {
  const { server } = await deviceAtThePages();
  const answerCounts = holdCounts(server);
  server.cutOffNextScan();
  server.pause();
  await choosePhoto();
  await waitFor(expectBeingRead);
  server.resume();
  await waitFor(() => {
    expect(server.scans).toHaveLength(1);
  });
  await act(settled);

  // The answer is there and the marks are not.
  expectBeingRead();
  press("Photo 1: reading…");
  const details = screen.getByRole("dialog", { name: "Photo 1" });
  expect(Array.from(details.querySelectorAll("p"), (p) => p.textContent)).toEqual(["reading…"]);
  expect(screen.queryByRole("button", { name: "Take it again" })).toBeNull();
  expect(screen.queryByRole("button", { name: "Turn it" })).toBeNull();
  press("Close");
  answerCounts();

  await waitFor(() => {
    expect(tags()).toEqual(["12 again?"]);
  });
  expect(document.querySelector(".being-read")).toBeNull();
});

test("SCAN-065 the thumbnail that has the focus stays, with the focus, when the answer comes", async () => {
  const { server } = await deviceAtThePages();
  server.pause();
  await choosePhoto();
  const thumbnail = await screen.findByRole("button", { name: "Photo 1: reading…" });
  thumbnail.focus();

  server.resume();
  await waitFor(() => {
    expect(tags()).toEqual(["12"]);
  });

  expect(screen.getByRole("button", { name: "Photo 1: Page 12. 11 words." })).toBe(thumbnail);
  expect(document.activeElement).toBe(thumbnail);
});

test("SCAN-066 a photo that can still get a mark shows dots and says so", async () => {
  const { server } = await deviceAtThePages();
  await choosePhoto();
  await waitFor(() => {
    expect(tags()).toEqual(["12"]);
  });
  server.pause();
  await choosePhoto();

  const name = "Photo 1: Page 12. 11 words. This can still change.";
  const thumbnail = await screen.findByRole("button", { name });
  expect(thumbnail.querySelector(".page-tag > .dots")).not.toBeNull();
  press(name);
  expect(screen.getByRole("dialog", { name: "Photo 1" }).textContent).toContain("This can still change.");
  press("Close");
  server.resume();

  await waitFor(() => {
    expect(photos()[0]).toBe("Photo 1: Page 12. 11 words.");
  });
  await waitFor(() => {
    expect(document.querySelector(".dots")).toBeNull();
  });
  press("Photo 1: Page 12. 11 words.");
  expect(screen.getByRole("dialog", { name: "Photo 1" }).textContent).not.toContain("This can still change.");
});

test("SCAN-065 SCAN-021 the summary screen tells of no retake until the marks are there", async () => {
  const { server } = await deviceAtThePages();
  const answerCounts = holdCounts(server);
  server.cutOffNextScan();
  await choosePhoto();
  await waitFor(() => {
    expect(server.scans).toHaveLength(1);
  });
  press("Done");
  await heading("What did you read?");
  await act(settled);
  expect(screen.getByRole("main").textContent).not.toContain("better taken again");

  answerCounts();

  await waitFor(() => {
    expect(screen.getByRole("main").textContent).toContain("better taken again");
  });
});

test("SCAN-012 details that the phone closes can be opened again", async () => {
  await deviceAtThePages();
  await choosePhoto();
  await waitFor(() => {
    expect(tags()).toEqual(["12"]);
  });
  press("Photo 1: Page 12. 11 words.");

  fireEvent(screen.getByRole("dialog", { name: "Photo 1" }), new Event("close"));

  await waitFor(() => {
    expect(screen.queryByRole("dialog")).toBeNull();
  });
  press("Photo 1: Page 12. 11 words.");
  expect(screen.getByRole("dialog", { name: "Photo 1" })).toBeDefined();
});

test("SCAN-011 a photo whose pages print no number shows its words", async () => {
  const { server } = await deviceAtThePages();
  server.nextScanReads([{ words: 85 }]);
  await choosePhoto();

  await waitFor(() => {
    expect(tags()).toEqual(["85 words"]);
  });
  press("Photo 1: 85 words.");
  expect(screen.getByRole("dialog", { name: "Photo 1" }).textContent).toContain("No page number printed.");
});

test("DEVICE-001 a reader who went on to the summary is there again after a reload", async () => {
  const { open, close } = await deviceAtThePages();
  press("Skip");
  await heading("What did you read?");
  close();

  await open();

  expect(await heading("What did you read?")).toBeDefined();
});

test("SCAN-008 the submitted screen tells the words and the page, and a book can be finished", async () => {
  const { server } = await deviceAtThePages();
  await choosePhoto();
  await waitFor(() => {
    expect(photos()).toEqual(["Photo 1: Page 12. 11 words."]);
  });
  press("Done");
  await heading("What did you read?");
  fireEvent.input(screen.getByLabelText("Say in your own words what happened."), { target: { value: "A fox." } });
  press("Hand in");
  await heading("Well done!");

  await waitFor(() => {
    expect(screen.getByRole("main").textContent).toContain("You read 11 words.");
  });
  expect(screen.getByRole("main").textContent).toContain("You are at page 12 of 48.");

  press("I finished this book");
  press("Yes, I finished it");

  await heading("Great, you finished the book!");
  await waitFor(() => {
    expect(server.received.map((write) => write.kind)).toEqual(["start", "stop", "summary", "finish"]);
  });
});

test("SCAN-017 the camera screen tells the words in Dutch", async () => {
  await deviceAtThePages();
  await choosePhoto();
  await waitFor(() => {
    expect(said().statuses).toContain("11 words so far.");
  });

  locale.value = "nl";

  await waitFor(() => {
    expect(said().statuses).toContain("Tot nu toe 11 woorden.");
  });
});

test("SCAN-002 a page that is read again counts again on every screen", async () => {
  await deviceAtThePages();
  const main = (): string | null => screen.getByRole("main").textContent;
  const photographAndHandIn = async (): Promise<void> => {
    await choosePhoto();
    await waitFor(() => {
      expect(said().statuses).toContain("11 words so far.");
    });
    press("Done");
    await heading("What did you read?");
    expect(main()).toContain("You read 1 page for");
    fireEvent.input(screen.getByLabelText("Say in your own words what happened."), { target: { value: "A fox." } });
    press("Hand in");
    await heading("Well done!");
    await waitFor(() => {
      expect(main()).toContain("You read 11 words.");
    });
  };

  await photographAndHandIn();
  press("Done");
  await heading("Books");
  await startReading();
  press("Stop reading");
  await heading("Show your pages");
  await photographAndHandIn();
});

test("SCAN-008 a photo that is not sent stays in sight after the summary is handed in", async () => {
  const { server, logic } = await deviceAtThePages();
  server.goDown();
  await choosePhoto();
  press("Done");
  await heading("What did you read?");
  fireEvent.input(screen.getByLabelText("Say in your own words what happened."), { target: { value: "A fox." } });
  press("Hand in");
  await heading("Well done!");
  await waitFor(() => {
    expect(failures()).toEqual(["Photo 1: not sent yet."]);
  });

  server.comeUp();
  await logic.wake();

  await waitFor(() => {
    expect(screen.getByRole("main").textContent).toContain("You read 11 words.");
  });
  expect(screen.queryByRole("list", { name: "Your photos" })).toBeNull();
});

test("SCAN-008 a camera that gives no picture is closed, and a photo can be chosen", async () => {
  let stopped = 0;
  const stream = { getTracks: () => [{ stop: () => (stopped += 1) }] };
  Object.defineProperty(navigator, "mediaDevices", {
    configurable: true,
    value: { getUserMedia: async () => Promise.resolve(stream) },
  });
  Object.defineProperty(HTMLVideoElement.prototype, "videoWidth", { configurable: true, get: () => 640 });
  Object.defineProperty(HTMLVideoElement.prototype, "videoHeight", { configurable: true, get: () => 640 });
  Reflect.set(HTMLCanvasElement.prototype, "getContext", () => ({ drawImage: () => undefined }));
  vi.spyOn(HTMLCanvasElement.prototype, "toBlob").mockImplementation((callback) => {
    callback(null);
  });
  await deviceAtThePages();
  fireEvent.loadedData(await screen.findByLabelText("What the camera sees of your book"));

  press("Take photo");

  await waitFor(() => {
    expect(said().statuses).toContain(FAILED);
  });
  expect(await screen.findByLabelText("Choose a photo")).toBeDefined();
  expect(stopped).toBe(1);
});

test("SCAN-011 the camera stays open with a thumbnail of each photo and the way on, and each photo flashes", async () => {
  Object.defineProperty(navigator, "mediaDevices", {
    configurable: true,
    value: { getUserMedia: async () => Promise.resolve({ getTracks: () => [] }) },
  });
  Object.defineProperty(HTMLVideoElement.prototype, "videoWidth", { configurable: true, get: () => 640 });
  Object.defineProperty(HTMLVideoElement.prototype, "videoHeight", { configurable: true, get: () => 640 });
  Reflect.set(HTMLCanvasElement.prototype, "getContext", () => ({ drawImage: () => undefined }));
  vi.spyOn(HTMLCanvasElement.prototype, "toBlob").mockImplementation((callback) => {
    callback(pagePhoto());
  });
  await deviceAtThePages();
  const picture = await screen.findByLabelText("What the camera sees of your book");
  fireEvent.loadedData(picture);
  expect(document.querySelector(".flash")).toBeNull();

  press("Take photo");

  await waitFor(() => {
    expect(photos()).toEqual(["Photo 1: Page 12. 11 words."]);
  });
  const main = screen.getByRole("main");
  expect(picture.closest(".viewfinder")?.parentElement).toBe(main);
  expect(screen.getByRole("list", { name: "Your photos" }).parentElement).toBe(main);
  expect(document.querySelector(".viewfinder .flash")).not.toBeNull();
  expect(screen.getByRole("button", { name: "Take photo" })).toBeDefined();
  expect(screen.getByRole("button", { name: "Done" })).toBeDefined();

  press("Close camera");
  press("Open the camera");
  await screen.findByLabelText("What the camera sees of your book");
  expect(document.querySelector(".flash")).toBeNull();
});

test("SCREEN-001 the focus follows the question about a finished book, and does not fall to the body", async () => {
  await deviceOfBookworm();
  await openBook();
  screen.getByRole("button", { name: "I finished this book" }).focus();
  press("I finished this book");
  await waitFor(() => {
    expect(document.activeElement?.textContent).toContain("Did you read this book to the very end?");
  });

  press("Yes, I finished it");

  await waitFor(() => {
    expect(document.activeElement).toBe(screen.getByRole("heading", { level: 1 }));
  });
});

test("SCREEN-044 a book without a reading session is recorded as finished only after the question", async () => {
  const { server } = await deviceOfBookworm();
  await openBook();
  press("I finished this book");
  press("Not yet");
  expect(server.received).toEqual([]);

  press("I finished this book");
  press("Yes, I finished it");

  await waitFor(() => {
    expect(server.received.map((write) => write.kind)).toEqual(["finish"]);
  });
});

const PICTURE = "What the camera sees of your book";
const FAILED = "The camera gives no picture. Open it again, or choose a photo.";
const REFUSED = "The app may not use the camera. Open it again and allow it, or choose a photo.";
const MISSING_CAMERA = "The app finds no camera. Choose a photo.";

/** The only track of a camera that the test drives. */
interface Track {
  muted: boolean;
  stopped: boolean;
  /** What the video held at the moment the track was stopped. */
  heldAtStop: unknown;
  onended?: (() => void) | null;
  onmute?: (() => void) | null;
  onunmute?: (() => void) | null;
  readonly stop: () => void;
}

/** A camera whose starts give a new stream, unless the test says what the next one does. */
function drivenCamera() {
  const tracks: Track[] = [];
  const next: (() => Promise<MediaStream>)[] = [];
  const stream = (muted = false): MediaStream => {
    const track: Track = {
      muted,
      stopped: false,
      heldAtStop: undefined,
      stop: () => {
        track.stopped = true;
        track.heldAtStop = document.querySelector("video")?.srcObject ?? null;
      },
    };
    tracks.push(track);
    return { getTracks: () => [track] } as unknown as MediaStream;
  };
  const asked = vi.fn(async () => (next.shift() ?? (async () => Promise.resolve(stream())))());
  Object.defineProperty(navigator, "mediaDevices", { configurable: true, value: { getUserMedia: asked } });
  return {
    tracks,
    asked,
    refuse: (name: string): void => {
      next.push(async () => Promise.reject(new DOMException("No.", name)));
    },
    /** The next start has no answer until the returned function gives it one. */
    hold: (): (() => void) => {
      let give = (): void => undefined;
      next.push(
        async () =>
          new Promise<MediaStream>((resolve) => {
            give = () => {
              resolve(stream());
            };
          }),
      );
      return () => {
        give();
      };
    },
    muted: (): void => {
      next.push(async () => Promise.resolve(stream(true)));
    },
  };
}

/** Let the timers of the camera be driven by the test. Waiting for the page goes on. */
function driveTimers(): void {
  vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout"] });
}

async function pass(milliseconds: number): Promise<void> {
  await act(async () => {
    await vi.advanceTimersByTimeAsync(milliseconds);
  });
}

function choices(): HTMLInputElement {
  return screen.getByLabelText<HTMLInputElement>("Choose a photo");
}

function chooseNow(...files: File[]): void {
  fireEvent.change(choices(), { target: { files: files.length === 0 ? [pagePhoto()] : files } });
}

function picture(): HTMLElement | null {
  return screen.queryByLabelText(PICTURE);
}

async function showsPicture(): Promise<HTMLElement> {
  return screen.findByLabelText(PICTURE);
}

/** Get to the pages with a camera that the test drives, and end the fake timers afterwards. */
async function atThePagesWithCamera(prepare: (camera: ReturnType<typeof drivenCamera>) => void = () => undefined) {
  const camera = drivenCamera();
  const made = await deviceOfBookworm();
  await startReading();
  made.clock.advance(20 * 60_000);
  driveTimers();
  prepare(camera);
  press("Stop reading");
  await heading("Show your pages");
  await pass(0);
  return { ...made, camera };
}

describe("the camera and the photos of the device", () => {
  afterEach(async () => {
    // Preact can hold the run of its effects in a faked timer. One that is dropped stops every later
    // effect of this file, so the timers that are about to run do so first.
    if (vi.isFakeTimers()) {
      await pass(100);
    }
    vi.useRealTimers();
  });

  test("SCAN-042 a choice of several photos is there while the camera starts, shows, is closed and failed", async () => {
    let give = (): void => undefined;
    const { camera } = await atThePagesWithCamera((driven) => {
      give = driven.hold();
    });
    const input = choices();
    expect(input.multiple).toBe(true);
    expect(screen.getByRole("button", { name: "Open the camera" }).getAttribute("aria-disabled")).toBe("true");

    give();
    await showsPicture();
    expect(choices()).toBe(input);
    chooseNow(pagePhoto(), pagePhoto(), pagePhoto());
    await waitFor(() => {
      expect(photos()).toEqual(
        [1, 2, 3].map((nth) => `Photo ${String(nth)}: Page 12. 11 words.`),
      );
    });
    expect(picture()).not.toBeNull();

    press("Close camera");
    expect(choices()).toBe(input);
    camera.refuse("NotAllowedError");
    press("Open the camera");
    await pass(0);
    expect(said().statuses).toContain(REFUSED);
    expect(choices()).toBe(input);
  });

  test.each([
    ["at once", 0],
    ["after ten seconds", 10_000],
  ])("SCAN-042 a photo that is chosen while the camera starts is added, and the viewfinder opens %s", async (_when, later) => {
    let give = (): void => undefined;
    await atThePagesWithCamera((driven) => {
      give = driven.hold();
    });
    await pass(later);

    chooseNow();
    await waitFor(() => {
      expect(photos()).toEqual(["Photo 1: Page 12. 11 words."]);
    });
    give();

    expect(await showsPicture()).toBeDefined();
  });

  test("SCAN-042 a photo that waits shows the spinner and no picture until it is made smaller", async () => {
    await deviceAtThePages();

    chooseNow(pagePhoto(), pagePhoto());

    const waiting = screen.getByRole("list", { name: "Your photos" }).querySelectorAll("button");
    expect(Array.from(waiting, (button) => [button.querySelector("img"), button.querySelector(".spinner") !== null])).toEqual([
      [null, true],
      [null, true],
    ]);
    await waitFor(() => {
      expect(screen.getByRole("list", { name: "Your photos" }).querySelectorAll("img")).toHaveLength(2);
    });
  });

  test.each([
    ["NotAllowedError", REFUSED],
    ["NotFoundError", MISSING_CAMERA],
    ["TypeError", FAILED],
  ])("SCAN-043 after a close, a start that ends with %s is told, and the camera can be opened again", async (name, told) => {
    const { camera } = await atThePagesWithCamera();
    await showsPicture();
    press("Close camera");
    camera.refuse(name);
    camera.refuse(name);

    press("Open the camera");
    await pass(RETRY_AFTER);
    expect(said().statuses).toContain(told);
    expect(screen.getByRole("button", { name: "Open the camera" })).toBeDefined();
    expect(choices()).toBeDefined();
    camera.asked.mockImplementationOnce(async () => Promise.resolve({ getTracks: () => [] } as unknown as MediaStream));
    press("Open the camera");

    expect(await showsPicture()).toBeDefined();
    expect(said().statuses).not.toContain(told);
  });

  test.each([
    ["the stream comes after ten seconds", "comes"],
    ["the reader closed the camera since", "closed"],
  ])("SCAN-043 a camera without an answer is told after ten seconds, and %s", async (_name, then) => {
    let give = (): void => undefined;
    const { camera } = await atThePagesWithCamera((driven) => {
      give = driven.hold();
    });
    await pass(9999);
    expect(said().statuses).not.toContain(FAILED);
    await pass(1);
    expect(said().statuses).toContain(FAILED);

    if (then === "closed") {
      // Opened anew: the stream of the earlier opening is stopped.
      camera.hold();
      press("Open the camera");
    }
    give();
    await pass(0);

    expect(picture() === null).toBe(then === "closed");
    expect(camera.tracks.map((track) => track.stopped)).toEqual([then === "closed"]);
  });

  test("SCAN-043 a stream without a first picture for ten seconds is stopped and told", async () => {
    const { camera } = await atThePagesWithCamera();
    await showsPicture();
    await pass(9999);
    expect(picture()).not.toBeNull();

    await pass(1);

    expect(said().statuses).toContain(FAILED);
    expect(camera.tracks[0]).toMatchObject({ stopped: true, heldAtStop: null });
  });

  test("SCAN-043 nothing is said later of a camera that showed a picture", async () => {
    const { camera } = await atThePagesWithCamera();
    fireEvent.loadedData(await showsPicture());

    await pass(60_000);

    expect(said().statuses).not.toContain(FAILED);
    expect(camera.tracks[0]?.stopped).toBe(false);
  });

  test("SCAN-043 a camera whose track ends is told and can be opened again", async () => {
    const { camera } = await atThePagesWithCamera();
    fireEvent.loadedData(await showsPicture());

    await act(() => {
      camera.tracks[0]?.onended?.();
    });

    expect(said().statuses).toContain(FAILED);
    expect(camera.tracks[0]).toMatchObject({ stopped: true, heldAtStop: null });
    press("Open the camera");
    expect(await showsPicture()).toBeDefined();
  });

  test("SCAN-043 a track that is muted for three seconds is told, and one that is unmuted sooner is not", async () => {
    const { camera } = await atThePagesWithCamera();
    fireEvent.loadedData(await showsPicture());
    const [track] = camera.tracks;

    await act(() => {
      track?.onmute?.();
    });
    await pass(2999);
    await act(() => {
      track?.onunmute?.();
    });
    await pass(5000);
    expect(said().statuses).not.toContain(FAILED);

    await act(() => {
      track?.onmute?.();
    });
    await pass(3000);
    expect(said().statuses).toContain(FAILED);
    expect(track?.stopped).toBe(false);

    await act(() => {
      track?.onunmute?.();
    });

    expect(picture()).not.toBeNull();
    expect(screen.getByRole("button", { name: "Take photo" }).getAttribute("aria-disabled")).toBe("true");
    // Waited for again, because the picture has shown no frame yet.
    await pass(10_000);
    expect(said().statuses).toContain(FAILED);
    expect(track?.stopped).toBe(true);
  });

  test("SCAN-043 a track that is muted from the start keeps its stream past the ten seconds, and comes back", async () => {
    const { camera } = await atThePagesWithCamera((driven) => {
      driven.muted();
    });
    await pass(3000);
    expect(said().statuses).toContain(FAILED);
    await pass(20_000);
    expect(camera.tracks[0]?.stopped).toBe(false);

    await act(() => {
      camera.tracks[0]?.onunmute?.();
    });

    fireEvent.loadedData(await showsPicture());
    await pass(20_000);
    expect(picture()).not.toBeNull();
  });

  test("SCAN-011 a viewfinder that comes back by itself does not flash", async () => {
    const { camera } = await atThePagesWithCamera();
    Object.defineProperty(HTMLVideoElement.prototype, "videoWidth", { configurable: true, get: () => 640 });
    Object.defineProperty(HTMLVideoElement.prototype, "videoHeight", { configurable: true, get: () => 640 });
    Reflect.set(HTMLCanvasElement.prototype, "getContext", () => ({ drawImage: () => undefined }));
    vi.spyOn(HTMLCanvasElement.prototype, "toBlob").mockImplementation((callback) => {
      callback(pagePhoto());
    });
    fireEvent.loadedData(await showsPicture());
    press("Take photo");
    await waitFor(() => {
      expect(document.querySelector(".flash")).not.toBeNull();
    });

    await act(() => {
      camera.tracks[0]?.onmute?.();
    });
    await pass(3000);
    await act(() => {
      camera.tracks[0]?.onunmute?.();
    });

    expect(await showsPicture()).toBeDefined();
    expect(document.querySelector(".flash")).toBeNull();
  });

  test("SCAN-043 the region that tells the problem of the camera is there, empty, while the viewfinder shows", async () => {
    const { camera } = await atThePagesWithCamera();
    fireEvent.loadedData(await showsPicture());
    const regions = screen.getAllByRole("status");

    await act(() => {
      camera.tracks[0]?.onended?.();
    });

    // Assistive technology announces a text only in a region that it knows.
    expect(regions.map((region) => region.textContent)).toContain(FAILED);
  });

  test("SCAN-043 a new opening stops the stream of a muted camera", async () => {
    const { camera } = await atThePagesWithCamera((driven) => {
      driven.muted();
    });
    await pass(3000);

    press("Open the camera");
    await pass(0);

    expect(camera.tracks.map((track) => track.stopped)).toEqual([true, false]);
  });

  test("SCAN-043 the video holds no stream when a close stops the track", async () => {
    const { camera } = await atThePagesWithCamera();
    const video = await showsPicture();
    expect((video as HTMLVideoElement).srcObject).not.toBeNull();

    press("Close camera");

    expect(camera.tracks[0]).toMatchObject({ stopped: true, heldAtStop: null });
  });
});

describe("the page of the start", () => {
  /** A device that holds a bookmark of the fox at page 41, on the pages of the next reading session. */
  async function atThePagesAfterPage41(): Promise<Device> {
    const made = device();
    made.server.holdSignIn(bookworm);
    made.server.listBookmarks = async () =>
      Promise.resolve({
        kind: "confirmed",
        data: [
          {
            bookId: fox.id,
            readingSessionId: "00000000-0000-4000-8000-000000000099",
            startedAt: "2020-01-01T10:00:00.000Z",
            stoppedAt: "2020-01-01T10:20:00.000Z",
            lastPage: 41,
            hasStory: false,
          },
        ],
      });
    await made.open();
    await heading("Books");
    await screen.findByRole("button", { name: `Open ${fox.title}` });
    await startReading();
    made.clock.advance(20 * 60_000);
    press("Stop reading");
    await heading("Show your pages");
    return made;
  }

  const START = "You likely started at page 41.";

  test("SCAN-044 the start page stands beside the hint and in the open viewfinder", async () => {
    await atThePagesAfterPage41();
    await waitFor(() => {
      expect(screen.getByRole("main").textContent).toContain(START);
    });
    expect(said().statuses).toContain(MISSING_CAMERA);
  });

  test("SCAN-044 the start page stands in place of the general line, and gives way to a page that is asked for", async () => {
    drivenCamera();
    const made = await atThePagesAfterPage41();
    await showsPicture();
    await waitFor(() => {
      expect(document.querySelector(".viewfinder-note")?.textContent).toBe(START);
    });
    made.server.cutOffNextScan();
    chooseNow();
    const marked = "Photo 1: Page 12. 11 words. A part of page 12 is missing.";
    await waitFor(() => {
      expect(photos()).toEqual([marked]);
    });

    press(marked);
    press("Take it again");

    expect(document.querySelector(".viewfinder-note")?.textContent).toBe("Take a new photo of page 12.");
  });

  test("SCAN-044 without a bookmark the general line stands there", async () => {
    drivenCamera();
    await deviceAtThePages();
    await showsPicture();

    expect(document.querySelector(".viewfinder-note")?.textContent).toBe("Photograph each page you read.");
  });
});

describe("what a photo gives on the screen", () => {
  test("SCAN-046 SCAN-012 a spread of which one page is cut off names that page", async () => {
    const made = device();
    const { server } = made;
    server.holdSignIn(bookworm);
    // The stand-in compares no pages, so the answer of the core server is written here.
    const recorded = server.getReadingSession;
    server.getReadingSession = async (id) => {
      const answer = await recorded(id);
      if (answer.kind !== "confirmed" || server.scans.length === 0) {
        return answer;
      }
      const data = {
        ...answer.data,
        wordsRead: 20,
        pagesRead: 2,
        photosToRetake: server.scans.map(({ scanId }) => ({ scanId, reason: "cut_off" as const })),
        photoPages: server.scans.map(({ scanId }) => ({
          scanId,
          pages: [
            { given: true, number: 12 },
            { given: true, number: 13, reason: "cut_off" as const },
          ],
        })),
      };
      return { kind: "confirmed", data };
    };
    await made.open();
    await heading("Books");
    await screen.findByRole("button", { name: `Open ${fox.title}` });
    await startReading();
    made.clock.advance(20 * 60_000);
    press("Stop reading");
    await heading("Show your pages");
    server.nextScanReads([
      { number: 12, words: 10 },
      { number: 13, words: 10 },
    ]);

    await screen.findByLabelText("Choose a photo");
    chooseNow();

    const name = "Photo 1: Page 12–13. 20 words. A part of page 13 is missing.";
    await waitFor(() => {
      expect(photos()).toEqual([name]);
    });
    expect(tags()).toEqual(["13 again?"]);
    press(name);
    const details = screen.getByRole("dialog", { name: "Photo 1" });
    expect(details.textContent).toContain("A part of page 13 is missing.");
    expect(details.textContent).toContain("Take it again");
  });
});
