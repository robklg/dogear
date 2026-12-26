// Reads the pixels of a small copy of a cover, from which the colour of its
// spine is found.
import type { CoverPixels } from "./logic/ports";

const WIDTH = 24;
const HEIGHT = 36;

/** The parts of the page that are used. */
export interface PixelsPage {
  readonly createImage: () => HTMLImageElement;
  readonly createCanvas: () => HTMLCanvasElement;
}

export function browserCoverPixels(page: PixelsPage): CoverPixels {
  return {
    of: async (url) => {
      const image = page.createImage();
      const loaded = await new Promise<boolean>((resolve) => {
        image.onload = () => {
          resolve(true);
        };
        image.onerror = () => {
          resolve(false);
        };
        image.src = url;
      });
      const canvas = page.createCanvas();
      canvas.width = WIDTH;
      canvas.height = HEIGHT;
      const context = loaded ? canvas.getContext("2d", { willReadFrequently: true }) : null;
      if (context === null) {
        return null;
      }
      context.drawImage(image, 0, 0, WIDTH, HEIGHT);
      return context.getImageData(0, 0, WIDTH, HEIGHT).data;
    },
  };
}
