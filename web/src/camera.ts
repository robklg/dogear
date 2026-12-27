// The camera of the device. A missing camera and a refusal are outcomes, not faults.

const FRAME_QUALITY = 0.9;
// The largest picture that the camera gives; digits of an ISBN stay readable only in a large one.
const MAX_SIDE = 4096;
/** A camera that is still being released answers a moment later. */
export const RETRY_AFTER = 500;

/** How a start of the camera ended. */
export type Start =
  | { readonly kind: "started"; readonly stream: MediaStream }
  | { readonly kind: "refused" }
  | { readonly kind: "missing" }
  | { readonly kind: "failed" };

/** What a camera that runs can still tell. */
export interface CameraWatch {
  /** It stopped by itself. */
  readonly ended: () => void;
  /** It gives no picture for now, or gives one again. */
  readonly muted: (muted: boolean) => void;
}

/** The camera of the device, or null where the browser has none or the page is not secure. */
function cameraOf(): Pick<MediaDevices, "getUserMedia"> | null {
  const devices: MediaDevices | undefined = "mediaDevices" in navigator ? navigator.mediaDevices : undefined;
  return devices !== undefined && typeof devices.getUserMedia === "function" ? devices : null;
}

function nameOf(reason: unknown): string {
  return typeof reason === "object" && reason !== null && "name" in reason ? String(reason.name) : "";
}

async function attempt(camera: Pick<MediaDevices, "getUserMedia">): Promise<Start> {
  const [outcome] = await Promise.allSettled([
    camera.getUserMedia({
      video: { facingMode: "environment", width: { ideal: MAX_SIDE }, height: { ideal: MAX_SIDE } },
    }),
  ]);
  if (outcome.status === "fulfilled") {
    return { kind: "started", stream: outcome.value };
  }
  switch (nameOf(outcome.reason)) {
    case "NotAllowedError":
    case "SecurityError":
      return { kind: "refused" };
    case "NotFoundError":
      return { kind: "missing" };
    default:
      return { kind: "failed" };
  }
}

/**
 * Start the rear camera. The camera is asked in the task of the caller, so that
 * a press counts for it. A start that fails for a passing reason is tried once
 * more, while somebody still waits for it.
 */
export async function startCamera(isWanted: () => boolean = () => true): Promise<Start> {
  const camera = cameraOf();
  if (camera === null) {
    return { kind: "missing" };
  }
  const first = await attempt(camera);
  if (first.kind !== "failed") {
    return first;
  }
  await new Promise((resolve) => setTimeout(resolve, RETRY_AFTER));
  return isWanted() ? attempt(camera) : first;
}

/** Tell what becomes of a camera that runs, until it is stopped. */
export function watchCamera(stream: MediaStream, watch: CameraWatch): void {
  for (const track of stream.getTracks()) {
    track.onended = () => {
      watch.ended();
    };
    track.onmute = () => {
      watch.muted(true);
    };
    track.onunmute = () => {
      watch.muted(false);
    };
    if (track.muted) {
      watch.muted(true);
    }
  }
}

/** Stop every track of the stream, so that the camera is off. */
export function stopCamera(stream: MediaStream | null): void {
  stream?.getTracks().forEach((track) => {
    track.onended = null;
    track.onmute = null;
    track.onunmute = null;
    track.stop();
  });
}

/** WebKit bounds the memory of all canvases of a page, so each is given back. */
function release(canvas: HTMLCanvasElement): void {
  canvas.width = 0;
  canvas.height = 0;
}

/** The frame that the video shows now, as a JPEG, or null where the browser cannot draw it. */
export async function takeFrame(video: HTMLVideoElement): Promise<Blob | null> {
  const canvas = document.createElement("canvas");
  canvas.width = video.videoWidth;
  canvas.height = video.videoHeight;
  const context = canvas.getContext("2d");
  if (context === null) {
    release(canvas);
    return null;
  }
  context.drawImage(video, 0, 0);
  return new Promise((resolve) => {
    canvas.toBlob(
      (frame) => {
        release(canvas);
        resolve(frame);
      },
      "image/jpeg",
      FRAME_QUALITY,
    );
  });
}
