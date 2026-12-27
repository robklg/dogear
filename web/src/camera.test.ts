import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";

import { RETRY_AFTER, startCamera, stopCamera, takeFrame, watchCamera } from "./camera";

const STREAM = { getTracks: () => [] };

beforeEach(() => {
  vi.useFakeTimers();
});

afterEach(() => {
  Reflect.deleteProperty(navigator, "mediaDevices");
  vi.useRealTimers();
  vi.restoreAllMocks();
});

/** A camera that answers each start with the next of the answers: a stream, or the name of an error. */
function giveCamera(...answers: (string | null)[]) {
  const asked = vi.fn(async () => {
    const answer = answers.shift() ?? null;
    return answer === null ? Promise.resolve(STREAM) : Promise.reject(new DOMException("No.", answer));
  });
  Object.defineProperty(navigator, "mediaDevices", { configurable: true, value: { getUserMedia: asked } });
  return asked;
}

describe("the start of the camera", () => {
  test("SCAN-043 a camera that starts gives its stream", async () => {
    giveCamera(null);

    expect(await startCamera()).toEqual({ kind: "started", stream: STREAM });
  });

  test.each([
    ["NotAllowedError", "refused"],
    ["SecurityError", "refused"],
    ["NotFoundError", "missing"],
  ])("SCAN-043 %s is told as %s, and the camera is asked once", async (name, kind) => {
    const asked = giveCamera(name);

    const started = startCamera();
    await vi.runAllTimersAsync();

    expect(await started).toEqual({ kind });
    expect(asked).toHaveBeenCalledTimes(1);
  });

  test("SCAN-043 a browser without a camera has none", async () => {
    expect(await startCamera()).toEqual({ kind: "missing" });
  });

  test("SCAN-043 a start that fails for a passing reason is tried once more after a moment", async () => {
    const asked = giveCamera("NotReadableError");

    const started = startCamera();
    await vi.advanceTimersByTimeAsync(RETRY_AFTER - 1);
    expect(asked).toHaveBeenCalledTimes(1);
    await vi.advanceTimersByTimeAsync(1);

    expect(await started).toEqual({ kind: "started", stream: STREAM });
    expect(asked).toHaveBeenCalledTimes(2);
  });

  test("SCAN-043 two failures give up, and there is no third attempt", async () => {
    const asked = giveCamera("AbortError", "NotReadableError", null);

    const started = startCamera();
    await vi.runAllTimersAsync();

    expect(await started).toEqual({ kind: "failed" });
    expect(asked).toHaveBeenCalledTimes(2);
  });

  test("SCAN-043 a start that nobody waits for is not tried again", async () => {
    const asked = giveCamera("AbortError", null);

    const started = startCamera(() => false);
    await vi.runAllTimersAsync();

    expect(await started).toEqual({ kind: "failed" });
    expect(asked).toHaveBeenCalledTimes(1);
  });

  test("SCAN-043 the camera is asked in the task of the press", () => {
    const asked = giveCamera(null);

    void startCamera();

    expect(asked).toHaveBeenCalledTimes(1);
  });
});

test.each([
  ["a photo", new Blob(["a frame"], { type: "image/jpeg" })],
  ["nothing", null],
])("SCAN-043 the canvas of a frame is given back after %s", async (_name, written) => {
  const sizes: (readonly number[])[] = [];
  const original: unknown = Reflect.get(HTMLCanvasElement.prototype, "getContext");
  Reflect.set(HTMLCanvasElement.prototype, "getContext", () => ({ drawImage: () => undefined }));
  const toBlob = vi.spyOn(HTMLCanvasElement.prototype, "toBlob").mockImplementation((callback) => {
    const canvas = toBlob.mock.contexts[0] as HTMLCanvasElement;
    sizes.push([canvas.width, canvas.height]);
    callback(written);
  });
  const video = document.createElement("video");
  Object.defineProperty(video, "videoWidth", { value: 640 });
  Object.defineProperty(video, "videoHeight", { value: 480 });

  expect(await takeFrame(video)).toBe(written);

  expect(sizes).toEqual([[640, 480]]);
  expect(toBlob.mock.contexts[0]).toMatchObject({ width: 0, height: 0 });
  Reflect.set(HTMLCanvasElement.prototype, "getContext", original);
});

test("SCAN-043 a track that ends, is muted and is unmuted is told, until the camera is stopped", () => {
  const track: Partial<Record<"onended" | "onmute" | "onunmute", (() => void) | null>> & {
    muted: boolean;
    stop: () => void;
  } = { muted: false, stop: () => undefined };
  const stream = { getTracks: () => [track] } as unknown as MediaStream;
  const told: string[] = [];

  watchCamera(stream, { ended: () => told.push("ended"), muted: (muted) => told.push(muted ? "muted" : "unmuted") });
  track.onmute?.();
  track.onunmute?.();
  track.onended?.();
  expect(told).toEqual(["muted", "unmuted", "ended"]);

  stopCamera(stream);
  expect([track.onmute, track.onunmute, track.onended]).toEqual([null, null, null]);
});

test("SCAN-043 a track that is muted from the start is told at once", () => {
  const stream = { getTracks: () => [{ muted: true }] } as unknown as MediaStream;
  const told: boolean[] = [];

  watchCamera(stream, { ended: () => undefined, muted: (muted) => told.push(muted) });

  expect(told).toEqual([true]);
});
