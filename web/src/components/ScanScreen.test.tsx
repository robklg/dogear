import { fireEvent, screen, waitFor } from "@testing-library/preact";
import { afterEach, expect, test, vi } from "vitest";

import { locale } from "../messages";
import { deviceOfBookworm, heading, press, said, type Device, type OpenApp } from "../test/app";
import { pagePhoto } from "../test/fakes";

// A test that gives the device a camera takes it away again, also when it fails.
afterEach(() => {
  Reflect.deleteProperty(navigator, "mediaDevices");
  vi.restoreAllMocks();
});

/** A device on which bookworm read and stopped, so the app asks for the pages. */
async function deviceAtThePages(): Promise<Device & OpenApp> {
  const made = await deviceOfBookworm();
  press("Start reading The Fox and the Crow");
  await heading("You are reading");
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

  await waitFor(() => {
    expect(said().statuses).toContain("Great, you finished the book!");
  });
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
  press("Start reading The Fox and the Crow");
  await heading("Where you are");
  press("Start reading The Fox and the Crow");
  await heading("You are reading");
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

test("the books screen asks before it records a finished book", async () => {
  const { server } = await deviceOfBookworm();
  press("I finished this book");
  press("Not yet");
  expect(server.received).toEqual([]);

  press("I finished this book");
  press("Yes, I finished it");

  await waitFor(() => {
    expect(server.received.map((write) => write.kind)).toEqual(["finish"]);
  });
});
