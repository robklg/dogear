// The button and the camera for pages on the reading screen.
import { act, fireEvent, screen, waitFor, within } from "@testing-library/preact";
import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";

import {
  bookworm,
  device,
  fox,
  heading,
  press,
  pressWithFocus,
  said,
  startReading,
  type Device,
  type OpenApp,
} from "../test/app";
import { pagePhoto, settled } from "../test/fakes";

const PICTURE = "What the camera sees of your book";
const START = "You likely started at page 41.";
const GENERAL = "Photograph each page you read.";
const OFFERED = "Photograph pages";
const counted = (count: number): string => `Photograph pages. Photos taken: ${String(count)}.`;
const minutes = 60_000;

/** The tracks of the cameras that were started, each with whether it was stopped. */
let tracks: { stopped: boolean }[] = [];
/** The name of the error with which the next starts of the camera end. */
let refusals: string[] = [];

beforeEach(() => {
  tracks = [];
  refusals = [];
  const start = async (): Promise<unknown> => {
    const refusal = refusals.shift();
    if (refusal !== undefined) {
      return Promise.reject(new DOMException("No.", refusal));
    }
    const track = { stopped: false, stop: () => (track.stopped = true) };
    tracks.push(track);
    return Promise.resolve({ getTracks: () => [track] });
  };
  Object.defineProperty(navigator, "mediaDevices", { configurable: true, value: { getUserMedia: start } });
  Object.defineProperty(HTMLVideoElement.prototype, "videoWidth", { configurable: true, get: () => 640 });
  Object.defineProperty(HTMLVideoElement.prototype, "videoHeight", { configurable: true, get: () => 640 });
  Reflect.set(HTMLCanvasElement.prototype, "getContext", () => ({ drawImage: () => undefined }));
  vi.spyOn(HTMLCanvasElement.prototype, "toBlob").mockImplementation((callback) => {
    callback(pagePhoto());
  });
});

afterEach(() => {
  Reflect.deleteProperty(navigator, "mediaDevices");
  vi.restoreAllMocks();
});

type Reader = Device & OpenApp;

/** A device on which bookworm reads the fox, with a bookmark at page 41 where asked. */
async function reading(hasBookmark = false): Promise<Reader> {
  const made = device();
  made.server.holdSignIn(bookworm);
  if (hasBookmark) {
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
  }
  const app = await made.open();
  await heading("Books");
  await screen.findByRole("button", { name: `Open ${fox.title}` });
  await startReading();
  made.clock.advance(10 * minutes);
  return { ...made, ...app };
}

/** The picture of the camera once it has its first frame. */
async function pictureReady(): Promise<void> {
  fireEvent.loadedData(await screen.findByLabelText(PICTURE));
  await waitFor(() => {
    expect(screen.getByRole("button", { name: "Take photo" }).getAttribute("aria-disabled")).not.toBe("true");
  });
}

async function openCamera(name: string = OFFERED): Promise<void> {
  press(name);
  await heading("Photograph your pages");
}

/** The photos in the row, as list items. */
function row(): HTMLElement[] {
  const list = screen.queryByRole("list", { name: "Your photos" });
  return list === null ? [] : within(list).queryAllByRole("listitem");
}

async function take(): Promise<void> {
  const before = row().length;
  await pictureReady();
  press("Take photo");
  await waitFor(() => {
    expect(row()).toHaveLength(before + 1);
  });
  await act(settled);
}

const line = (): string | undefined => document.querySelector(".viewfinder-note")?.textContent ?? undefined;
const announced = (): string | undefined =>
  document.querySelector(".viewfinder-note [aria-live]")?.textContent ?? undefined;
const buttons = (): (string | null)[] =>
  within(screen.getByRole("main"))
    .getAllByRole("button")
    .map((button) => button.getAttribute("aria-label") ?? button.textContent);

describe("the button of the camera", () => {
  test("SCAN-057 SCREEN-008 has its name, and the number of photos once there is one", async () => {
    await reading();
    const button = screen.getByRole("button", { name: OFFERED });
    expect(button.textContent).toBe("");

    await openCamera();
    await take();
    press("Read on");
    await heading("You are reading");

    expect(screen.getByRole("button", { name: counted(1) }).textContent).toBe("1");
    expect(row()).toEqual([]);
    expect(screen.getByRole("main").querySelector("img, .page-tag")).toBeNull();
    expect(screen.getByRole("main").textContent).not.toMatch(/words/);
  });

  test("SCAN-057 SCREEN-092 stands on the paused screen too", async () => {
    await reading();
    press("Pause");
    await heading("Paused");

    expect(buttons()).toEqual(["Finish later", "Stop reading", OFFERED, "Read on"]);
  });
});

describe("the camera while reading", () => {
  test("SCAN-057 is dark, has no app bar, and shows the picture, the photos and the actions", async () => {
    await reading();

    await openCamera();
    await take();

    const main = screen.getByRole("main");
    expect(main.getAttribute("data-theme")).toBe("dark");
    expect(screen.queryByRole("banner")).toBeNull();
    expect(screen.getByLabelText(PICTURE)).toBeDefined();
    expect(row()).toHaveLength(1);
    expect(buttons()).toEqual(["Close camera", "Read on", "Take photo"]);
    expect(said().statuses).toContain("Photos taken: 1.");
    expect(screen.queryByLabelText("Choose a photo")).toBeNull();
  });

  test.each<[string, (reader: Reader) => void]>([
    ["a close", () => { press("Read on"); }],
    ["a stop by another tab", (reader) => { reader.logic.reading.stop(); }],
    ["a leave", (reader) => { reader.close(); }],
  ])("SCAN-057 the camera is off after %s", async (_name, leave) => {
    const reader = await reading();
    await openCamera();
    await pictureReady();
    expect(tracks.map((track) => track.stopped)).toEqual([false]);

    await act(async () => {
      leave(reader);
      await settled();
    });

    // After a stop, the scan screen starts a camera of its own.
    expect(tracks[0]?.stopped).toBe(true);
  });

  test("SCAN-057 the focus goes to the heading of the camera and back to that of the reading screen", async () => {
    await reading();

    pressWithFocus(screen.getByRole("button", { name: OFFERED }));
    const title = await heading("Photograph your pages");
    await waitFor(() => {
      expect(document.activeElement).toBe(title);
    });
    pressWithFocus(screen.getByRole("button", { name: "Read on" }));
    const back = await heading("You are reading");

    await waitFor(() => {
      expect(document.activeElement).toBe(back);
    });
  });

  test.each(["Read on", "Close camera"])("SCAN-058 %s closes the camera and the timer runs again", async (way) => {
    await reading();
    await openCamera();
    await pictureReady();

    press(way);

    expect(await heading("You are reading")).toBeDefined();
  });

  test.each(["Close", "Close camera"])("SCAN-058 after a pause by hand %s leaves the timer paused", async (way) => {
    await reading();
    press("Pause");
    await heading("Paused");
    await openCamera();
    expect(screen.queryByRole("button", { name: "Read on" })).toBeNull();
    await pictureReady();

    press(way);

    expect(await heading("Paused")).toBeDefined();
  });

  test.each([
    ["NotAllowedError", "The app may not use the camera. Open it again and allow it, or choose a photo."],
    ["NotFoundError", "The app finds no camera. Choose a photo."],
    ["TypeError", "The camera gives no picture. Open it again, or choose a photo."],
  ])("SCAN-043 SCAN-057 a camera that ends with %s is told, and the timer stays paused", async (name, told) => {
    const reader = await reading();
    refusals = [name, name];

    await openCamera();
    await waitFor(
      () => {
        expect(said().statuses).toContain(told);
      },
      { timeout: 2000 },
    );

    expect(screen.getByRole("button", { name: "Open the camera" })).toBeDefined();
    expect(screen.getByLabelText("Choose a photo")).toBeDefined();
    expect(reader.logic.reading.session.value.kind).toBe("paused");
    fireEvent.change(screen.getByLabelText("Choose a photo"), { target: { files: [pagePhoto()] } });
    await waitFor(() => {
      expect(row()).toHaveLength(1);
    });
    press("Read on");
    expect(await heading("You are reading")).toBeDefined();
  });

  test("SCAN-059 an awaited photo shows that it is read, and with its answer the plain picture", async () => {
    const reader = await reading();
    await openCamera();
    reader.server.pause();
    await take();

    const [item] = row();
    expect(item?.querySelector(".being-read")?.textContent).toBe("Reading…");
    expect(item?.querySelector(".being-read .spinner")).not.toBeNull();
    reader.server.resume();

    await waitFor(() => {
      expect(item?.innerHTML).toMatch(/^<span class="page-thumb"><img src="[^"]*" alt=""><\/span>$/);
    });
  });

  test("SCAN-059 a marked, a refused and a waiting photo have the thumbnail of a good one", async () => {
    const reader = await reading();
    const recorded = reader.server.getReadingSession;
    reader.server.getReadingSession = async (id) => {
      const answer = await recorded(id);
      return answer.kind === "confirmed"
        ? { ...answer, data: { ...answer.data, missingPages: [{ after: 12, before: 15, count: 2 }] } }
        : answer;
    };
    await openCamera();
    await take();
    reader.server.cutOffNextScan();
    await take();
    reader.server.rejectNextScan("page_not_recognised");
    await take();
    reader.server.goDown();
    await take();

    const items = row();
    expect(items).toHaveLength(4);
    for (const item of items.slice(0, 3)) {
      await waitFor(() => {
        expect(item.innerHTML).toMatch(/^<span class="page-thumb"><img src="[^"]*" alt=""><\/span>$/);
      });
    }
    // The waiting one shows that its answer is awaited, and no failure.
    await waitFor(() => {
      expect(items[3]?.innerHTML).toMatch(
        /^<span class="page-thumb"><img src="[^"]*" alt=""><span class="being-read"><span class="spinner"><\/span><span>Reading…<\/span><\/span><\/span>$/,
      );
    });
    expect(screen.queryByRole("button", { name: /Photo \d/ })).toBeNull();
    expect(said().statuses).toEqual(["Photos taken: 4."]);
  });
});

describe("the request for a retake", () => {
  test("SCAN-060 shows the picture, the sentence and the button, and its line changes with them", async () => {
    const reader = await reading();
    await openCamera();
    reader.server.cutOffNextScan();
    await take();
    press("Read on");
    await heading("You are reading");

    await openCamera(counted(1));

    const request = document.querySelector<HTMLElement>(".retake-request");
    expect(request?.textContent).toContain("Page 12 is better taken again.");
    await waitFor(() => {
      expect(request?.querySelector("img")).not.toBeNull();
    });
    expect(line()).toBe("Page 13 likely comes next.");
    await pictureReady();
    press("Take it again");
    expect(line()).toBe("Take a new photo of page 12.");
    press("Cancel");
    expect(line()).toBe("Page 13 likely comes next.");

    press("Take it again");
    await take();

    expect(document.querySelector(".retake-request")).toBeNull();
  });
});

describe("the line under the picture", () => {
  /** Take photos that show pages 57 to 60, with the second one slow, and read the line after each. */
  async function photograph(reader: Reader, takePhoto: () => Promise<void>): Promise<void> {
    await waitFor(() => {
      expect(line()).toBe(START);
    });
    expect(announced()).toBe(START);

    reader.server.nextScanShows(57);
    await takePhoto();
    await waitFor(() => {
      expect(line()).toBe("Page 58 likely comes next.");
    });
    expect(announced()).toBe("Page 58 likely comes next.");

    reader.server.pause();
    reader.server.nextScanShows(59);
    await takePhoto();
    await waitFor(() => {
      expect(line()).toBe(GENERAL);
    });
    expect(announced()).toBe("");
    await act(async () => {
      reader.server.resume();
      await settled();
    });
    await waitFor(() => {
      expect(line()).toBe("Page 60 likely comes next.");
    });
    expect(announced()).toBe("Page 60 likely comes next.");
  }

  test("SCAN-044 SCAN-061 on the camera while reading", async () => {
    const reader = await reading(true);
    await openCamera();
    await pictureReady();

    await photograph(reader, take);
  });

  test("SCAN-044 SCAN-061 on the camera of the scan screen, where a page that is asked for comes first", async () => {
    const reader = await reading(true);
    press("Stop reading");
    await heading("Show your pages");
    await pictureReady();
    const takeThere = async (): Promise<void> => {
      await pictureReady();
      const before = reader.logic.scanning.photos.value.length;
      press("Take photo");
      await waitFor(() => {
        expect(reader.logic.scanning.photos.value).toHaveLength(before + 1);
      });
      await act(settled);
    };

    await photograph(reader, takeThere);

    const gap = reader.logic.scanning.strip.value.find((item) => item.kind === "gap");
    expect(gap).toBeDefined();
    await act(async () => {
      reader.logic.scanning.takeMissing(gap?.kind === "gap" ? gap.gap.id : "");
      await settled();
    });
    expect(line()).toContain("58");
    expect(line()).not.toContain("likely");

    await act(async () => {
      reader.logic.scanning.retake(reader.logic.scanning.photos.value[0]?.id ?? "");
      await settled();
    });
    expect(line()).toBe("Take photo 1 again.");
  });

  test("SCAN-012 SCAN-021 after the stop the scan screen shows the photos with their pages and marks", async () => {
    const reader = await reading();
    await openCamera();
    await take();
    reader.server.cutOffNextScan();
    reader.server.nextScanShows(13);
    await take();
    press("Read on");
    await heading("You are reading");

    press("Stop reading");
    await heading("Show your pages");

    await waitFor(() => {
      expect(Array.from(document.querySelectorAll(".page-tag"), (tag) => tag.textContent)).toEqual(["12", "13 again?"]);
    });
  });
});
