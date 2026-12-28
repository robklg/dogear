// The camera for pages, as the scan screen and the reading screen show it: the
// viewfinder with its flash, the line under the picture and why it fails.
import type { JSX } from "preact";
import { useLayoutEffect, useState } from "preact/hooks";

import type { Logic } from "../logic";
import { messages, sayOf, type MessageKey } from "../messages";
import { useCamera, Viewfinder, type Camera, type CameraProblem } from "./CoverCamera";

const PROBLEMS: Readonly<Record<CameraProblem, MessageKey>> = {
  refused: "cameraRefusedPages",
  missing: "cameraMissingPages",
  failed: "cameraFailedPages",
};

/**
 * The camera that stays open for the next photo, and how many it took since the viewfinder showed. The camera is on
 * when the screen shows, so a page is one tap. A close by the reader also ends what `onClose` names.
 */
export function usePageCamera(
  shutter: () => (image: Blob | null) => void,
  onClose: () => void,
): { readonly camera: Camera; readonly shots: number } {
  const [shots, setShots] = useState(0);
  const used = useCamera(shutter, true);
  // A viewfinder that shows again, by a press or by itself, has taken nothing yet.
  useLayoutEffect(() => {
    if (used.shown !== "viewfinder") {
      setShots(0);
    }
  }, [used.shown]);
  useLayoutEffect(used.open, []);
  const camera: Camera = {
    ...used,
    // The flash starts at the press, before the picture is encoded.
    take: () => {
      setShots((taken) => taken + Number(used.ready));
      used.take();
    },
    close: () => {
      used.close();
      onClose();
    },
  };
  return { camera, shots };
}

/**
 * Under the picture: what the camera asks for, else the likely next page or where the reader started, else what to
 * photograph. Only a line that names a page or a photo is announced.
 */
function ViewfinderNote({ logic }: { readonly logic: Logic }): JSX.Element {
  const said = logic.scanning.viewfinderNote.value ?? logic.pageNote.value;
  return (
    <p class="viewfinder-note">
      <span aria-live="polite">{said === null ? "" : sayOf(said)}</span>
      {said === null ? messages.value.scanNote : ""}
    </p>
  );
}

// The viewfinder is a child of the screen itself, so it takes the window as the camera for a cover does.
export function PageViewfinder({
  logic,
  camera,
  shots,
}: {
  readonly logic: Logic;
  readonly camera: Camera;
  readonly shots: number;
}): JSX.Element {
  return (
    <Viewfinder camera={camera} label={messages.value.pageCameraLabel} note={<ViewfinderNote logic={logic} />}>
      {/* A new element for each photo, so that it flashes again. */}
      {shots === 0 ? null : <span key={shots} class="flash" />}
    </Viewfinder>
  );
}

/** Why the camera cannot be used. The region stays while it is empty, also beside the viewfinder. */
export function Problem({ camera }: { readonly camera: Camera }): JSX.Element {
  return <p role="status">{camera.shown === "unavailable" ? messages.value[PROBLEMS[camera.problem]] : ""}</p>;
}
