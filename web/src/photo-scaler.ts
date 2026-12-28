// Makes the photo of a cover small enough to send: at most 2,048 px on the
// long edge, as a JPEG. The core server refuses a photo above 2 MiB, and a
// cover is read as well at this size. A part of a photo is turned and cut on
// the same canvas.
import type { PhotoPart, PhotoScaler } from "./logic";

const LONG_EDGE = 2048;
const QUALITY = 0.85;

/** The size at which a photo is sent: the long edge is at most 2,048 px, and the photo is never enlarged. */
export function scaledSize(width: number, height: number): { readonly width: number; readonly height: number } {
  const factor = Math.min(1, LONG_EDGE / Math.max(width, height));
  return { width: Math.max(1, Math.round(width * factor)), height: Math.max(1, Math.round(height * factor)) };
}

interface Size {
  readonly width: number;
  readonly height: number;
}

/** The pixels of a turned image that a picture shows. */
export interface Cut extends Size {
  readonly quarters: PhotoPart["quarters"];
  readonly x: number;
  readonly y: number;
}

/** An image that the browser has decoded. */
export interface Decoded extends Size {
  /** The image, or a cut of it, painted at the size and written as a JPEG, or null when the browser cannot write it. */
  readonly jpeg: (size: Size, quality: number, cut?: Cut) => Promise<Blob | null>;
  readonly close: () => void;
}

/** The size of an image after it was turned by quarters. */
function turned({ width, height }: Size, quarters: PhotoPart["quarters"]): Size {
  return quarters % 2 === 0 ? { width, height } : { width: height, height: width };
}

function cutOf(image: Size, { quarters, region }: PhotoPart): Cut {
  const { width, height } = turned(image, quarters);
  return {
    quarters,
    x: Math.round(region.left * width),
    y: Math.round(region.top * height),
    width: Math.max(1, Math.round(region.width * width)),
    height: Math.max(1, Math.round(region.height * height)),
  };
}

/** The scaler on a way to decode an image, which gives null for an image that is none. */
export function photoScaler(decode: (image: Blob) => Promise<Decoded | null>): PhotoScaler {
  return {
    scale: async (image, part) => {
      const frame = await decode(image);
      if (frame === null) {
        return null;
      }
      const cut = part === undefined ? undefined : cutOf(frame, part);
      const { width, height } = cut ?? frame;
      const written = await frame.jpeg(scaledSize(width, height), QUALITY, cut);
      frame.close();
      return written === null
        ? null
        : { bytes: new Uint8Array(await written.arrayBuffer()), mediaType: "image/jpeg" };
    },
  };
}

/** The parts of the page that the scaler of a browser uses. */
export interface ImagePage {
  readonly createImage: () => HTMLImageElement;
  readonly createCanvas: () => HTMLCanvasElement;
  readonly urls: Pick<typeof URL, "createObjectURL" | "revokeObjectURL">;
}

/** How far the canvas is moved before it is turned by these quarters, and by which angle, for an image painted at a size. */
function turns(quarters: PhotoPart["quarters"], { width, height }: Size): readonly [number, number, number] {
  switch (quarters) {
    case 0:
      return [0, 0, 0];
    case 1:
      return [height, 0, Math.PI / 2];
    case 2:
      return [width, height, Math.PI];
    case 3:
      return [0, width, -Math.PI / 2];
  }
}

/** Paint the cut of the image so that it fills the canvas of this size. */
function paint(context: CanvasRenderingContext2D, image: HTMLImageElement, size: Size, cut: Cut): void {
  const across = size.width / cut.width;
  const down = size.height / cut.height;
  const isOnSide = cut.quarters % 2 !== 0;
  const painted = {
    width: image.naturalWidth * (isOnSide ? down : across),
    height: image.naturalHeight * (isOnSide ? across : down),
  };
  context.translate(-cut.x * across, -cut.y * down);
  if (cut.quarters !== 0) {
    const [x, y, angle] = turns(cut.quarters, painted);
    context.translate(x, y);
    context.rotate(angle);
  }
  context.drawImage(image, 0, 0, painted.width, painted.height);
}

/** An image element that has loaded the blob, or null when the browser cannot show it. */
async function decodeWithElement(page: ImagePage, image: Blob): Promise<Decoded | null> {
  const address = page.urls.createObjectURL(image);
  const element = page.createImage();
  const loaded = await new Promise<boolean>((resolve) => {
    element.onload = () => {
      resolve(true);
    };
    element.onerror = () => {
      resolve(false);
    };
    element.src = address;
  });
  if (!loaded) {
    page.urls.revokeObjectURL(address);
    return null;
  }
  return {
    width: element.naturalWidth,
    height: element.naturalHeight,
    jpeg: async ({ width, height }, quality, cut) =>
      new Promise((resolve) => {
        const canvas = page.createCanvas();
        canvas.width = width;
        canvas.height = height;
        // WebKit bounds the memory of all canvases of a page, so each is given back.
        const done = (written: Blob | null): void => {
          canvas.width = 0;
          canvas.height = 0;
          resolve(written);
        };
        const context = canvas.getContext("2d");
        if (context === null) {
          done(null);
          return;
        }
        if (cut === undefined) {
          context.drawImage(element, 0, 0, width, height);
        } else {
          paint(context, element, { width, height }, cut);
        }
        canvas.toBlob(done, "image/jpeg", quality);
      }),
    close: () => {
      page.urls.revokeObjectURL(address);
    },
  };
}

/** The scaler of a page of the browser. */
export function browserPhotoScaler(page: ImagePage): PhotoScaler {
  return photoScaler(async (image) => decodeWithElement(page, image));
}
