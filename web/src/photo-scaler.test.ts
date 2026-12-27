import { expect, test } from "vitest";

import { browserPhotoScaler, photoScaler, scaledSize, type Decoded, type ImagePage } from "./photo-scaler";

test("a photo that is larger than 2,048 px is scaled so that its long edge is 2,048 px", () => {
  expect(scaledSize(4032, 3024)).toEqual({ width: 2048, height: 1536 });
  expect(scaledSize(3024, 4032)).toEqual({ width: 1536, height: 2048 });
  expect(scaledSize(3000, 3000)).toEqual({ width: 2048, height: 2048 });
});

test("a photo that is not larger is not enlarged, and an edge is at least one pixel", () => {
  expect(scaledSize(800, 600)).toEqual({ width: 800, height: 600 });
  expect(scaledSize(2048, 2048)).toEqual({ width: 2048, height: 2048 });
  expect(scaledSize(100_000, 10)).toEqual({ width: 2048, height: 1 });
});

interface Painted {
  readonly width: number;
  readonly height: number;
  readonly quality: number;
}

function decoded(width: number, height: number, painted: Painted[], closed: string[], bytes = [1, 2, 3]): Decoded {
  return {
    width,
    height,
    jpeg: async (to, quality) => {
      painted.push({ ...to, quality });
      return Promise.resolve(new Blob([new Uint8Array(bytes)], { type: "image/jpeg" }));
    },
    close: () => {
      closed.push("closed");
    },
  };
}

test("an image is painted at 2,048 px as a JPEG of quality 0.85, and its bytes are given", async () => {
  const painted: Painted[] = [];
  const closed: string[] = [];
  const scaler = photoScaler(async () => Promise.resolve(decoded(4000, 3000, painted, closed)));

  const photo = await scaler.scale(new Blob(["x"], { type: "image/heic" }));

  expect(photo).toEqual({ bytes: new Uint8Array([1, 2, 3]), mediaType: "image/jpeg" });
  expect(painted).toEqual([{ width: 2048, height: 1536, quality: 0.85 }]);
  expect(closed).toEqual(["closed"]);
});

/** A page whose images load at 4,000 × 3,000 and whose canvas writes what is given. */
function fakeImagePage(written: Blob | null, canvases: HTMLCanvasElement[]): ImagePage {
  return {
    createImage: () => {
      const image = document.createElement("img");
      Object.defineProperty(image, "naturalWidth", { value: 4000 });
      Object.defineProperty(image, "naturalHeight", { value: 3000 });
      Object.defineProperty(image, "src", {
        set: () => {
          queueMicrotask(() => {
            image.dispatchEvent(new Event("load"));
          });
        },
      });
      return image;
    },
    createCanvas: () => {
      const canvas = document.createElement("canvas");
      Reflect.set(canvas, "getContext", () => ({ drawImage: () => undefined }));
      canvas.toBlob = (callback) => {
        callback(written);
      };
      canvases.push(canvas);
      return canvas;
    },
    urls: { createObjectURL: () => "blob:photo", revokeObjectURL: () => undefined },
  };
}

test.each([
  ["a JPEG", new Blob([new Uint8Array([1])], { type: "image/jpeg" })],
  ["nothing", null],
])("SCAN-043 the canvas of the scaler is given back after %s", async (_name, written) => {
  const canvases: HTMLCanvasElement[] = [];
  const scaler = browserPhotoScaler(fakeImagePage(written, canvases));

  await scaler.scale(new Blob(["x"], { type: "image/jpeg" }));

  expect(canvases.map(({ width, height }) => [width, height])).toEqual([[0, 0]]);
});

test("an image that cannot be decoded gives no photo", async () => {
  const scaler = photoScaler(async () => Promise.resolve(null));

  expect(await scaler.scale(new Blob(["x"]))).toBeNull();
});

test("an image that cannot be written as a JPEG gives no photo, and is closed", async () => {
  const closed: string[] = [];
  const scaler = photoScaler(async () =>
    Promise.resolve({
      width: 10,
      height: 10,
      jpeg: async () => Promise.resolve(null),
      close: () => {
        closed.push("closed");
      },
    }),
  );

  expect(await scaler.scale(new Blob(["x"]))).toBeNull();
  expect(closed).toEqual(["closed"]);
});
