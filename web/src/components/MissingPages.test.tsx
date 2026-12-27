import { fireEvent, screen, waitFor } from "@testing-library/preact";
import { expect, test } from "vitest";

import { deviceOfBookworm, heading, press, said, startReading, type Device, type OpenApp } from "../test/app";
import { pagePhoto } from "../test/fakes";

const MISSING = "Page 13 seems to be missing.";
const HINT = "Page 14 is better taken again. Tap its photo.";
const RETAKE = "Page 14 is better taken again.";

async function choosePhoto(): Promise<void> {
  const input = await screen.findByLabelText("Choose a photo");
  fireEvent.change(input, { target: { files: [pagePhoto()] } });
}

/** A device with photos of pages 12 and 14, on the camera screen. */
async function deviceWithAGap(cutOff = false): Promise<Device & OpenApp> {
  const made = await deviceOfBookworm();
  await startReading();
  made.clock.advance(20 * 60_000);
  press("Stop reading");
  await heading("Show your pages");
  await choosePhoto();
  await waitFor(() => {
    expect(made.server.scans).toHaveLength(1);
  });
  made.server.nextScanShows(14);
  if (cutOff) {
    made.server.cutOffNextScan();
  }
  await choosePhoto();
  await waitFor(() => {
    expect(said().statuses).toContain(cutOff ? HINT : MISSING);
  });
  return made;
}

async function toSummary(): Promise<void> {
  press("Done");
  await heading("What did you read?");
}

test("SCAN-028 the camera says which page seems to be missing, until it is photographed", async () => {
  const { server } = await deviceWithAGap();

  server.nextScanShows(13);
  await choosePhoto();

  await waitFor(() => {
    expect(server.scans).toHaveLength(3);
    expect(said().statuses).not.toContain(MISSING);
  });
});

test("SCAN-028 the summary screen says it beside the way on, and leads back to the photos", async () => {
  await deviceWithAGap();
  await toSummary();

  expect(said().statuses).toContain(MISSING);
  expect(document.querySelector(".actions")?.textContent).toContain(MISSING);
  press("Show photos");

  await heading("Show your pages");
});

test("SCAN-028 a reader says that the missing page is fine", async () => {
  await deviceWithAGap();
  await toSummary();

  press("It's fine like this");

  await waitFor(() => {
    expect(said().statuses).not.toContain(MISSING);
  });
  expect(screen.queryByRole("button", { name: "Show photos" })).toBeNull();
  press("Back");
  await heading("Show your pages");
  expect(said().statuses).not.toContain(MISSING);
});

test("SCAN-028 a missing page holds back no summary", async () => {
  await deviceWithAGap();
  await toSummary();

  fireEvent.input(screen.getByRole("textbox"), { target: { value: "A fox and a crow." } });
  press("Hand in");

  await waitFor(() => {
    expect(screen.queryByRole("textbox")).toBeNull();
  });
  expect(screen.getByRole("main").textContent).not.toContain(MISSING);
});

/** What the row of photos holds, as assistive technology names it. */
function row(): (string | null)[] {
  const list = screen.getByRole("list", { name: "Your photos" });
  return Array.from(list.querySelectorAll("button"), (button) => button.getAttribute("aria-label"));
}

test("SCAN-028 a placeholder stands among the photos where the page is missing", async () => {
  await deviceWithAGap();

  expect(row()).toEqual(["Photo 1: Page 12. 11 words.", MISSING, "Photo 2: Page 14. 11 words."]);
  expect(screen.getByRole("button", { name: MISSING }).textContent).toBe("?13");
});

test("SCAN-028 the placeholder stays while a photo is to be taken again", async () => {
  await deviceWithAGap(true);

  expect(row()).toContain(MISSING);
});

test("SCAN-028 a reader says at the placeholder that the page is fine", async () => {
  await deviceWithAGap();

  press(MISSING);
  expect(screen.getByRole("dialog", { name: "Missing page" }).textContent).toContain(MISSING);
  press("It's fine like this");

  await waitFor(() => {
    expect(row()).toEqual(["Photo 1: Page 12. 11 words.", "Photo 2: Page 14. 11 words."]);
  });
  expect(screen.queryByRole("dialog")).toBeNull();
  expect(said().statuses).not.toContain(MISSING);
});

test("SCAN-028 the placeholder leads to the photo of the missing page", async () => {
  const { server } = await deviceWithAGap();
  const asked = "Take a photo of page 13.";

  press(MISSING);
  press("Add a photo");

  expect(screen.queryByRole("dialog")).toBeNull();
  expect(screen.getByRole("main").textContent).toContain(asked);
  server.nextScanShows(13);
  await choosePhoto();

  await waitFor(() => {
    expect(row()).toHaveLength(3);
    expect(row()).not.toContain(MISSING);
  });
  expect(screen.getByRole("main").textContent).not.toContain(asked);
  expect(server.scans[2]?.retakeOf).toBeUndefined();
});

test("SCAN-028 SCAN-043 to add a photo of the missing page opens a camera that is closed", async () => {
  Object.defineProperty(navigator, "mediaDevices", {
    configurable: true,
    value: { getUserMedia: async () => Promise.resolve({ getTracks: () => [] }) },
  });
  await deviceWithAGap();
  press("Close camera");
  expect(screen.queryByLabelText("What the camera sees of your book")).toBeNull();

  press(MISSING);
  press("Add a photo");

  expect(await screen.findByLabelText("What the camera sees of your book")).toBeDefined();
  Reflect.deleteProperty(navigator, "mediaDevices");
});

test("SCAN-028 the panel of the placeholder closes and changes nothing", async () => {
  await deviceWithAGap();

  press(MISSING);
  press("Close");

  expect(screen.queryByRole("dialog")).toBeNull();
  expect(row()).toContain(MISSING);
});

test("SCAN-028 in a book without page numbers the placeholder stands between two photos, until it is fine", async () => {
  const between = "A page seems to be missing between two photos.";
  const made = await deviceOfBookworm();
  await startReading();
  made.clock.advance(20 * 60_000);
  press("Stop reading");
  await heading("Show your pages");
  for (const [index, text] of (["runsOn", "jumps", "runsOn"] as const).entries()) {
    made.server.nextScanHasNoNumber(text);
    await choosePhoto();
    await waitFor(() => {
      expect(made.server.scans).toHaveLength(index + 1);
    });
  }
  await waitFor(() => {
    expect(said().statuses).toContain(between);
  });
  expect(row()).toHaveLength(4);
  expect(row()[1]).toBe(between);

  press(between);
  press("It's fine like this");

  await waitFor(() => {
    expect(row()).toHaveLength(3);
  });
  expect(said().statuses).not.toContain(between);
});

test("SCAN-028 a photo to take again comes first", async () => {
  await deviceWithAGap(true);
  expect(said().statuses).not.toContain(MISSING);

  await toSummary();

  expect(said().statuses).toContain(RETAKE);
  expect(said().statuses).toContain(MISSING);
  expect(screen.queryByRole("button", { name: "It's fine like this" })).toBeNull();
});
