import { fireEvent, screen, waitFor } from "@testing-library/preact";
import { afterEach, expect, test, vi } from "vitest";

import {
  bookworm,
  device,
  deviceOfBookworm,
  fox,
  heading,
  press,
  said,
  startReading,
  type Device,
  type OpenApp,
} from "../test/app";
import { pagePhoto } from "../test/fakes";

// A test that gives the device a camera takes it away again, also when it fails.
afterEach(() => {
  Reflect.deleteProperty(navigator, "mediaDevices");
  vi.restoreAllMocks();
});

const MARKED = "Photo 1: Page 12. 11 words. A part of page 12 is missing.";
const READ = "Photo 1: Page 12. 11 words.";
const NOT_USED = "Photo 1: Page 12. Not used. You have a better photo of this.";
const HINT = "Page 12 is better taken again. Tap its photo.";

const RETAKING = "Take a new photo of page 12.";

/** What the camera asks for, in the region that assistive technology announces. */
function announced(): (string | null)[] {
  return Array.from(document.querySelectorAll('[aria-live="polite"]'), (region) => region.textContent);
}

function giveCamera(): void {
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
}

async function openCamera(): Promise<void> {
  fireEvent.loadedData(await screen.findByLabelText("What the camera sees of your book"));
}

async function choosePhoto(): Promise<void> {
  const input = await screen.findByLabelText("Choose a photo");
  fireEvent.change(input, { target: { files: [pagePhoto()] } });
}

/** What the thumbnails say, as assistive technology names them. */
function photos(): (string | null)[] {
  const list = screen.getByRole("list", { name: "Your photos" });
  return Array.from(list.querySelectorAll("button"), (button) => button.getAttribute("aria-label"));
}

/** Wait until the screen says that the camera gives no picture. */
async function noPicture(): Promise<void> {
  await waitFor(() => {
    expect(said().statuses).toContain("The camera gives no picture. Open it again, or choose a photo.");
  });
}

/** A device whose first photo of the pages is cut off. */
async function deviceWithAMark(take: () => Promise<void> = choosePhoto): Promise<Device & OpenApp> {
  const made = await deviceOfBookworm();
  await startReading();
  made.clock.advance(20 * 60_000);
  press("Stop reading");
  await heading("Show your pages");
  made.server.cutOffNextScan();
  await take();
  await waitFor(() => {
    expect(photos()).toEqual([MARKED]);
  });
  return made;
}

async function takeWithCamera(): Promise<void> {
  await openCamera();
  press("Take photo");
}

test("SCAN-021 a photo to take again is marked with the reason, and the retake ends the mark", async () => {
  const { server } = await deviceWithAMark();
  expect(document.querySelector(".page-tag")?.textContent).toBe("12 again?");
  expect(document.querySelector(".page-tag .icon")).not.toBeNull();
  expect(said().statuses).toContain(HINT);
  const thumbnail = screen.getByRole("button", { name: MARKED });

  press(MARKED);
  expect(screen.getByRole("dialog", { name: "Photo 1" }).textContent).toContain("A part of page 12 is missing.");
  press("Take it again");

  expect(screen.queryByRole("dialog")).toBeNull();
  await waitFor(() => {
    expect(document.activeElement).toBe(thumbnail);
  });
  expect(announced()).toContain(RETAKING);
  await choosePhoto();

  await waitFor(() => {
    expect(photos()).toEqual([NOT_USED, "Photo 2: Page 12. 11 words."]);
  });
  expect(document.querySelector(".page-tag")?.textContent).toBe("Not used");
  expect(server.scans[1]?.retakeOf).toBe(server.scans[0]?.scanId);
  expect(announced()).not.toContain(RETAKING);
  expect(said().statuses).not.toContain(HINT);
});

test("SCAN-025 the details say why a photo is not used, and it counts again when the better one is removed", async () => {
  await deviceWithAMark();
  press(MARKED);
  press("Take it again");
  await choosePhoto();
  await waitFor(() => {
    expect(photos()).toEqual([NOT_USED, "Photo 2: Page 12. 11 words."]);
  });

  // The name holds what the thumbnail shows, for a reader who speaks to the device.
  expect(screen.getByRole("button", { name: NOT_USED }).textContent).toBe("Not used");
  press(NOT_USED);
  const details = screen.getByRole("dialog", { name: "Photo 1" });
  expect(details.textContent).toContain("You have a better photo of this.");
  expect(details.textContent).not.toContain("11 words.");
  press("Close");

  press("Photo 2: Page 12. 11 words.");
  press("Remove");
  await waitFor(() => {
    expect(photos()).toEqual([MARKED]);
  });
});

test("SCAN-021 a reader keeps a marked photo as it is", async () => {
  await deviceWithAMark();

  press(MARKED);
  press("It's fine like this");

  await waitFor(() => {
    expect(photos()).toEqual([READ]);
  });
  expect(screen.queryByRole("dialog")).toBeNull();
  press(READ);
  expect(screen.queryByRole("button", { name: "Take it again" })).toBeNull();
  expect(screen.queryByRole("button", { name: "It's fine like this" })).toBeNull();
});

test("SCAN-021 the camera says which photo is taken again, until it is closed", async () => {
  giveCamera();
  const { server } = await deviceWithAMark(takeWithCamera);

  press(MARKED);
  press("Take it again");
  expect(document.querySelector(".viewfinder")?.textContent).toContain(RETAKING);

  press("Close camera");
  expect(announced()).not.toContain(RETAKING);
  press("Open the camera");
  await takeWithCamera();
  await waitFor(() => {
    expect(server.scans).toHaveLength(2);
  });
  expect(server.scans[1]?.retakeOf).toBeUndefined();
});

test("SCAN-021 taking a photo again opens a camera that was closed", async () => {
  giveCamera();
  const { server } = await deviceWithAMark(takeWithCamera);
  press("Close camera");

  press(MARKED);
  press("Take it again");
  await takeWithCamera();

  await waitFor(() => {
    expect(server.scans[1]?.retakeOf).toBe(server.scans[0]?.scanId);
  });
});

test("SCAN-021 a photo belongs to the retake from the press on, also when the reader goes on at once", async () => {
  giveCamera();
  const { server } = await deviceWithAMark(takeWithCamera);
  let encoded = (): void => undefined;
  vi.spyOn(HTMLCanvasElement.prototype, "toBlob").mockImplementation((callback) => {
    encoded = () => {
      callback(pagePhoto());
    };
  });
  press(MARKED);
  press("Take it again");
  press("Take photo");
  press("Done");
  await heading("What did you read?");
  encoded();

  await waitFor(() => {
    expect(server.scans).toHaveLength(2);
  });
  expect(server.scans[1]?.retakeOf).toBe(server.scans[0]?.scanId);
});

test("SCAN-021 a photo that is chosen after the camera gave no picture is still the retake", async () => {
  giveCamera();
  const { server } = await deviceWithAMark(takeWithCamera);
  vi.spyOn(HTMLCanvasElement.prototype, "toBlob").mockImplementation((callback) => {
    callback(null);
  });
  press(MARKED);
  press("Take it again");
  press("Take photo");
  await noPicture();
  await choosePhoto();

  await waitFor(() => {
    expect(server.scans).toHaveLength(2);
  });
  expect(server.scans[1]?.retakeOf).toBe(server.scans[0]?.scanId);
});

test("SCAN-043 a camera that gives no frame for a retake says so, and is not asked again by itself", async () => {
  giveCamera();
  const asked = vi.spyOn(navigator.mediaDevices, "getUserMedia");
  await deviceWithAMark(takeWithCamera);
  vi.spyOn(HTMLCanvasElement.prototype, "toBlob").mockImplementation((callback) => {
    callback(null);
  });
  press(MARKED);
  press("Take it again");
  asked.mockClear();

  press("Take photo");

  await noPicture();
  expect(announced()).toContain(RETAKING);
  expect(asked).not.toHaveBeenCalled();
});

test("SCAN-043 to take a photo again opens a camera that failed", async () => {
  giveCamera();
  await deviceWithAMark(takeWithCamera);
  vi.spyOn(HTMLCanvasElement.prototype, "toBlob").mockImplementation((callback) => {
    callback(null);
  });
  await openCamera();
  press("Take photo");
  await noPicture();

  press(MARKED);
  press("Take it again");

  expect(await screen.findByLabelText("What the camera sees of your book")).toBeDefined();
});

test("SCAN-021 a reader who leaves the pages takes no photo again", async () => {
  const { server } = await deviceWithAMark();
  press(MARKED);
  press("Take it again");

  press("Done");
  await heading("What did you read?");
  press("Back");
  await heading("Show your pages");
  await choosePhoto();

  await waitFor(() => {
    expect(server.scans).toHaveLength(2);
  });
  expect(server.scans[1]?.retakeOf).toBeUndefined();
});

/** A device whose photo stays sideways, also after the app turned it. */
async function deviceWithASidewaysPhoto(): Promise<Device & OpenApp> {
  const made = device();
  made.server.holdSignIn(bookworm);
  const scan = made.server.scanPages;
  vi.spyOn(made.server, "scanPages").mockImplementation(async (...args) => {
    const answer = await scan(...args);
    return answer.kind === "confirmed"
      ? { kind: "confirmed", data: { pages: [{ number: 12, words: 11, orientation: "left" }] } }
      : answer;
  });
  const app = await made.open();
  await heading("Books");
  await screen.findByRole("button", { name: `Open ${fox.title}` });
  await startReading();
  made.clock.advance(20 * 60_000);
  press("Stop reading");
  await heading("Show your pages");
  await choosePhoto();
  await waitFor(() => {
    expect(photos()).toEqual([`${READ} The text on this photo does not stand upright.`]);
  });
  return { ...made, ...app };
}

test("SCAN-056 a photo that does not stand upright is told, and can be kept", async () => {
  await deviceWithASidewaysPhoto();
  expect(document.querySelector(".page-tag")?.textContent).toBe("Turn?");
  expect(said().statuses).toContain("The text on a photo does not stand upright. Tap the photo that says “Turn?”.");

  press(`${READ} The text on this photo does not stand upright.`);
  press("It's fine like this");

  await waitFor(() => {
    expect(photos()).toEqual([READ]);
  });
});

test("SCAN-056 Turn it opens the selection with the photo turned", async () => {
  await deviceWithASidewaysPhoto();
  press(`${READ} The text on this photo does not stand upright.`);

  press("Turn it");

  expect(screen.getByRole("dialog", { name: "Which part did you read?" })).toBeDefined();
  press("Cancel");
});

test("SCAN-056 the summary screen says that a photo does not stand upright, and holds nobody back", async () => {
  await deviceWithASidewaysPhoto();
  press("Done");
  await heading("What did you read?");

  expect(said().statuses).toContain("The text on one photo does not stand upright.");
  fireEvent.input(screen.getByRole("textbox"), { target: { value: "A fox and a crow." } });
  press("Hand in");

  await waitFor(() => {
    expect(screen.queryByRole("textbox")).toBeNull();
  });
});

test("SCAN-021 the summary screen warns of a marked photo beside the way on, and holds nobody back", async () => {
  await deviceWithAMark();
  press("Done");
  await heading("What did you read?");

  expect(said().statuses).toContain("Page 12 is better taken again.");
  // The bar of the primary action is in sight wherever the reader scrolled.
  expect(document.querySelector(".actions")?.textContent).toContain("Page 12 is better taken again.");
  press("Show photos");
  await heading("Show your pages");
  expect(photos()).toEqual([MARKED]);

  press("Done");
  await heading("What did you read?");
  fireEvent.input(screen.getByRole("textbox"), { target: { value: "A fox and a crow." } });
  press("Hand in");
  await waitFor(() => {
    expect(screen.queryByRole("textbox")).toBeNull();
  });
  expect(screen.getByRole("main").textContent).not.toContain("better taken again");
});
