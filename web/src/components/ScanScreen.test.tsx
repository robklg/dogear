import { fireEvent, screen, waitFor } from "@testing-library/preact";
import { afterEach, expect, test, vi } from "vitest";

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

function photos(): (string | null)[] {
  return Array.from(screen.getByRole("list", { name: "Your photos" }).querySelectorAll("p"), (p) => p.textContent);
}

test("SCAN-008 a reader photographs pages and goes on to the summary", async () => {
  const { server } = await deviceAtThePages();
  expect(screen.getByRole("button", { name: "Skip" })).toBeDefined();

  await choosePhoto();
  await waitFor(() => {
    expect(photos()).toEqual(["Photo 1: 11 words."]);
  });

  expect(said().statuses).toContain("11 words so far.");
  expect(server.scans).toHaveLength(1);
  press("Done");
  expect(await heading("What did you read?")).toBeDefined();
});

test("SCAN-008 a reader goes on while a photo is still read, and comes back to the pages", async () => {
  const { server } = await deviceAtThePages();
  server.pause();
  await choosePhoto();

  press("Done");
  await heading("What did you read?");
  server.resume();
  press("Take photos of your pages");

  await heading("Show your pages");
  await waitFor(() => {
    expect(photos()).toEqual(["Photo 1: 11 words."]);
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
  press("Send photo 1 again");

  await waitFor(() => {
    expect(photos()).toEqual(["Photo 1: 11 words."]);
  });
});

test("a photo without a page is told, and can be removed", async () => {
  const { server } = await deviceAtThePages();
  server.rejectNextScan("page_not_recognised");
  await choosePhoto();
  await waitFor(() => {
    expect(photos()).toEqual(["Photo 1: I could not see a page. Take the photo again."]);
  });
  expect(screen.queryByRole("button", { name: "Send photo 1 again" })).toBeNull();

  press("Remove photo 1");

  await waitFor(() => {
    expect(photos()).toEqual([]);
  });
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
    expect(photos()).toEqual(["Photo 1: 11 words."]);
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
    expect(photos()).toEqual(["Photo 1: not sent yet."]);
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

test("SCAN-005 the books screen asks before it records a finished book", async () => {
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
