import { expect, test, vi } from "vitest";

import { browserCoverPixels } from "./cover-pixels";

const pixels = Uint8ClampedArray.from([200, 20, 20, 255]);

/** A page whose picture loads or fails, with or without a canvas to paint it on. */
function page({ loads = true, paints = true } = {}) {
  const drawImage = vi.fn();
  const image = { onload: (): void => undefined, onerror: (): void => undefined, src: "" };
  Object.defineProperty(image, "src", {
    set: () => {
      queueMicrotask(loads ? image.onload : image.onerror);
    },
  });
  const canvas = {
    width: 0,
    height: 0,
    getContext: () => (paints ? { drawImage, getImageData: () => ({ data: pixels }) } : null),
  };
  return {
    drawImage,
    canvas,
    createImage: () => image as unknown as HTMLImageElement,
    createCanvas: () => canvas as unknown as HTMLCanvasElement,
  };
}

test("SCREEN-046 gives the pixels of a small copy of a picture that loads", async () => {
  const made = page();

  expect(await browserCoverPixels(made).of("/cover")).toBe(pixels);
  expect([made.canvas.width, made.canvas.height]).toEqual([24, 36]);
  expect(made.drawImage).toHaveBeenCalledWith(expect.anything(), 0, 0, 24, 36);
});

test("SCREEN-046 gives null for a picture that does not load", async () => {
  expect(await browserCoverPixels(page({ loads: false })).of("/cover")).toBeNull();
});

test("SCREEN-046 gives null in a browser without a canvas to paint on", async () => {
  expect(await browserCoverPixels(page({ paints: false })).of("/cover")).toBeNull();
});
