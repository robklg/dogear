// Makes the photo of a cover small enough to send: at most 2,048 px on the
// long edge, as a JPEG. The core server refuses a photo above 2 MiB, and a
// cover is read as well at this size.
import type { PhotoScaler } from "./logic";

const LONG_EDGE = 2048;
const QUALITY = 0.85;

/** The size at which a photo is sent: the long edge is at most 2,048 px, and the photo is never enlarged. */
export function scaledSize(width: number, height: number): { readonly width: number; readonly height: number } {
  const factor = Math.min(1, LONG_EDGE / Math.max(width, height));
  return { width: Math.max(1, Math.round(width * factor)), height: Math.max(1, Math.round(height * factor)) };
}

/** An image that the browser has decoded. */
export interface Decoded {
  readonly width: number;
  readonly height: number;
  /** The image painted at the size and written as a JPEG, or null when the browser cannot write it. */
  readonly jpeg: (size: { readonly width: number; readonly height: number }, quality: number) => Promise<Blob | null>;
  readonly close: () => void;
}

/** The scaler on a way to decode an image, which gives null for an image that is none. */
export function photoScaler(decode: (image: Blob) => Promise<Decoded | null>): PhotoScaler {
  return {
    scale: async (image) => {
      const frame = await decode(image);
      if (frame === null) {
        return null;
      }
      const written = await frame.jpeg(scaledSize(frame.width, frame.height), QUALITY);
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
    jpeg: async ({ width, height }, quality) =>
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
        context.drawImage(element, 0, 0, width, height);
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
