// The selection of a part of a photo, on the scan screen.
import { fireEvent, screen, waitFor } from "@testing-library/preact";
import { afterEach, expect, test, vi } from "vitest";

import { deviceOfBookworm, heading, press, startReading, type Device, type OpenApp } from "../test/app";
import { pagePhoto } from "../test/fakes";

const READ = "Photo 1: Page 12. 11 words.";
const CORNERS = ["Top left corner", "Top right corner", "Bottom left corner", "Bottom right corner"];

afterEach(() => {
  Reflect.deleteProperty(Element.prototype, "setPointerCapture");
  Reflect.deleteProperty(Element.prototype, "hasPointerCapture");
  vi.restoreAllMocks();
});

function photos(): (string | null)[] {
  const list = screen.getByRole("list", { name: "Your photos" });
  return Array.from(list.querySelectorAll("button"), (button) => button.getAttribute("aria-label"));
}

async function deviceWithAPhoto(): Promise<Device & OpenApp> {
  const made = await deviceOfBookworm();
  await startReading();
  made.clock.advance(20 * 60_000);
  press("Stop reading");
  await heading("Show your pages");
  made.server.nextScanShows(12);
  fireEvent.change(await screen.findByLabelText("Choose a photo"), { target: { files: [pagePhoto()] } });
  await waitFor(() => {
    expect(photos()).toEqual([READ]);
  });
  return made;
}

/** The photo of the panel, whose picture is 200 by 100 on the screen. */
function onScreen(): void {
  const photo = screen.getByRole("dialog").querySelector(".region-photo");
  vi.spyOn(photo ?? document.body, "getBoundingClientRect").mockReturnValue(new DOMRect(0, 0, 200, 100));
}

function selectTheLeftHalf(): void {
  const corner = screen.getByRole("button", { name: "Bottom right corner" });
  for (let step = 0; step < 25; step += 1) {
    fireEvent.keyDown(corner, { key: "ArrowLeft" });
  }
}

async function openSelection(): Promise<HTMLElement> {
  const thumbnail = screen.getByRole("button", { name: READ });
  thumbnail.focus();
  fireEvent.click(thumbnail);
  press("Select a part");
  await waitFor(() => {
    expect(document.activeElement?.getAttribute("aria-label")).toBe("Top left corner");
  });
  return thumbnail;
}

async function focused(element: HTMLElement): Promise<void> {
  return waitFor(() => {
    expect(document.activeElement).toBe(element);
  });
}

test("SCAN-051 a reader selects a part with the keyboard, in the panel of the photo", async () => {
  const { server } = await deviceWithAPhoto();
  const old = server.scans[0]?.scanId;
  const thumbnail = await openSelection();

  expect(screen.getAllByRole("dialog")).toHaveLength(1);
  expect(screen.getByRole("dialog", { name: "Which part did you read?" })).toBeDefined();
  expect(CORNERS.map((name) => screen.getByRole("button", { name }).getAttribute("aria-label"))).toEqual(CORNERS);
  selectTheLeftHalf();
  server.nextScanShows(12);
  press("Use this part");

  expect(screen.queryByRole("dialog")).toBeNull();
  await waitFor(() => {
    expect(server.scans).toHaveLength(2);
  });
  expect(server.scans[1]?.scanId).not.toBe(old);
  await waitFor(() => {
    expect(photos()).toEqual([READ]);
  });
  expect(screen.getByRole("button", { name: READ })).toBe(thumbnail);
  await focused(thumbnail);
});

test("SCAN-051 a reader drags a corner with a pointer", async () => {
  Reflect.set(Element.prototype, "setPointerCapture", () => undefined);
  Reflect.set(Element.prototype, "hasPointerCapture", () => true);
  const { server } = await deviceWithAPhoto();
  await openSelection();
  onScreen();
  const corner = screen.getByRole("button", { name: "Bottom right corner" });

  fireEvent.pointerDown(corner, { pointerId: 1 });
  fireEvent.pointerMove(corner, { pointerId: 1, clientX: 100, clientY: 50 });

  const frame = screen.getByRole("dialog").querySelector<HTMLElement>(".region-frame");
  await waitFor(() => {
    expect([frame?.style.width, frame?.style.height]).toEqual(["50%", "50%"]);
  });
  server.nextScanShows(12);
  press("Use this part");
  await waitFor(() => {
    expect(server.scans).toHaveLength(2);
  });
});

test("SCAN-052 a part that the core server refuses leaves the focus on the thumbnail of the photo", async () => {
  const { server } = await deviceWithAPhoto();
  const thumbnail = await openSelection();
  selectTheLeftHalf();
  server.rejectNextScan("page_not_recognised");

  press("Use this part");

  await waitFor(() => {
    expect(photos()).toHaveLength(2);
  });
  expect(screen.getByRole("button", { name: READ })).toBe(thumbnail);
  await focused(thumbnail);
});

test.each([
  [
    "Cancel",
    () => {
      press("Cancel");
    },
  ],
  [
    "Escape",
    () => {
      fireEvent.keyDown(document, { key: "Escape" });
    },
  ],
  [
    "the back button of a phone, which closes the dialog",
    () => {
      fireEvent(screen.getByRole("dialog"), new Event("close"));
    },
  ],
])("SCAN-051 %s leads to the scan screen with nothing sent", async (_name, leave) => {
  const { server } = await deviceWithAPhoto();
  const thumbnail = await openSelection();
  selectTheLeftHalf();

  leave();

  await waitFor(() => {
    expect(screen.queryByRole("dialog")).toBeNull();
  });
  await focused(thumbnail);
  expect(server.scans).toHaveLength(1);
});
