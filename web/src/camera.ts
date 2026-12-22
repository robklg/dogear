// The camera of the device. A missing camera and a refusal are outcomes, not faults.

const FRAME_QUALITY = 0.9;
// The largest picture that the camera gives; digits of an ISBN stay readable only in a large one.
const MAX_SIDE = 4096;

/** The camera of the device, or null where the browser has none or the page is not secure. */
function cameraOf(): Pick<MediaDevices, "getUserMedia"> | null {
  const devices: MediaDevices | undefined = "mediaDevices" in navigator ? navigator.mediaDevices : undefined;
  return devices !== undefined && typeof devices.getUserMedia === "function" ? devices : null;
}

/** The stream of the rear camera, or null where the browser has no camera or the person refuses it. */
export async function startCamera(): Promise<MediaStream | null> {
  const camera = cameraOf();
  if (camera === null) {
    return null;
  }
  const [outcome] = await Promise.allSettled([camera.getUserMedia({
      video: { facingMode: "environment", width: { ideal: MAX_SIDE }, height: { ideal: MAX_SIDE } },
    })]);
  return outcome.status === "fulfilled" ? outcome.value : null;
}

/** Stop every track of the stream, so that the camera is off. */
export function stopCamera(stream: MediaStream | null): void {
  stream?.getTracks().forEach((track) => {
    track.stop();
  });
}

/** The frame that the video shows now, as a JPEG, or null where the browser cannot draw it. */
export async function takeFrame(video: HTMLVideoElement): Promise<Blob | null> {
  const canvas = document.createElement("canvas");
  canvas.width = video.videoWidth;
  canvas.height = video.videoHeight;
  const context = canvas.getContext("2d");
  if (context === null) {
    return null;
  }
  context.drawImage(video, 0, 0);
  return new Promise((resolve) => {
    canvas.toBlob(resolve, "image/jpeg", FRAME_QUALITY);
  });
}
