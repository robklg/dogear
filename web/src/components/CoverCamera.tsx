import type { ComponentChildren, JSX } from "preact";
import { useId, useLayoutEffect, useRef, useState } from "preact/hooks";

import { startCamera, stopCamera, takeFrame } from "../camera";
import { messages } from "../messages";
import { Button } from "./ui/Button";
import { Icon } from "./ui/Icon";

/**
 * What the camera shows: nothing, the camera starting, the viewfinder, or the
 * choice of a photo where the camera cannot be used.
 */
export type Shown = "closed" | "starting" | "viewfinder" | "choosing";

/** The choice of a photo of the device, where the camera cannot be used. */
export function ChoosePhoto({
  unavailable,
  use,
}: {
  /** What to say about the camera. */
  readonly unavailable: string;
  readonly use: (photo: Blob) => void;
}): JSX.Element {
  const text = messages.value;
  const id = useId();
  const hint = `${id}-hint`;
  return (
    <div class="field">
      <p id={hint} class="hint">
        {unavailable}
      </p>
      <label for={id}>{text.choosePhotoLabel}</label>
      <input
        id={id}
        type="file"
        accept="image/*"
        aria-describedby={hint}
        onChange={(event) => {
          const file = event.currentTarget.files?.[0];
          if (file !== undefined) {
            use(file);
            // So that the same file can be chosen again.
            event.currentTarget.value = "";
          }
        }}
      />
    </div>
  );
}

/**
 * The live picture of the camera, which fills the space that it is given. A
 * tap on the picture takes the photo, and a button on it closes the camera.
 */
export function Viewfinder({
  camera,
  label,
  children,
}: {
  readonly camera: Camera;
  /** The accessible name of the picture. */
  readonly label: string;
  /** What lies over the picture. */
  readonly children?: ComponentChildren;
}): JSX.Element {
  const text = messages.value;
  const { stream, frame } = camera;
  // A layout effect runs at once, so the picture does not wait for the page to run its effects.
  useLayoutEffect(() => {
    if (frame.current !== null) {
      frame.current.srcObject = stream;
    }
  }, [stream, frame]);
  return (
    <div class="viewfinder">
      {stream === null ? null : (
        <video
          ref={frame}
          autoPlay playsInline muted aria-label={label} onClick={camera.take}
          onLoadedData={camera.framed}
        />
      )}
      {children}
      <button type="button" class="close-camera" aria-label={text.closeCameraIcon} onClick={camera.close}>
        <Icon name="close" />
      </button>
    </div>
  );
}

export interface Camera {
  readonly shown: Shown;
  readonly stream: MediaStream | null;
  /** Whether the picture has shown its first frame, so that a photo has a size. */
  readonly ready: boolean;
  readonly framed: () => void;
  /** The picture of the camera, once it shows. */
  readonly frame: { current: HTMLVideoElement | null };
  readonly open: () => void;
  readonly close: () => void;
  /** Take the photo of the picture and hand it on. */
  readonly take: () => void;
  /** A photo was chosen instead. */
  readonly chosen: (photo: Blob) => void;
}

/**
 * The state of the camera. The camera is on only while the viewfinder shows:
 * a close and a leave of the screen stop it, and so does a photo unless the
 * camera stays open for the next one.
 */
export function useCamera(shutter: () => (photo: Blob | null) => void, stayOpen = false): Camera {
  const [shown, show] = useState<Shown>("closed");
  const [stream, setStream] = useState<MediaStream | null>(null);
  const [ready, setReady] = useState(false);
  // Counts the openings and closings, so that a camera that starts late for a reader who closed the viewfinder is stopped.
  const opening = useRef(0);
  const held = useRef<MediaStream | null>(null);
  const frame = useRef<HTMLVideoElement | null>(null);
  held.current = stream;
  // A layout effect runs at once, so the camera does not stay on while the page waits to run its effects.
  useLayoutEffect(
    () => () => {
      opening.current += 1;
      stopCamera(held.current);
    },
    [],
  );

  function open(): void {
    opening.current += 1;
    const mine = opening.current;
    setReady(false);
    show("starting");
    void startCamera().then((started) => {
      if (mine !== opening.current) {
        stopCamera(started);
      } else if (started === null) {
        show("choosing");
      } else {
        setStream(started);
        show("viewfinder");
      }
    });
  }

  function close(): void {
    opening.current += 1;
    stopCamera(stream);
    setStream(null);
    setReady(false);
    show("closed");
  }

  function take(): void {
    if (frame.current === null || frame.current.videoWidth === 0) {
      return;
    }
    const photo = takeFrame(frame.current);
    const use = shutter();
    if (!stayOpen) {
      close();
    }
    void photo.then((blob) => {
      if (blob === null) {
        // A camera that stayed open for the next photo is stopped here.
        if (stayOpen) {
          close();
        }
        show("choosing");
      }
      use(blob);
    });
  }

  return {
    shown,
    stream,
    ready,
    framed: () => {
      setReady(true);
    },
    frame,
    open,
    close,
    take,
    chosen: (photo) => {
      if (!stayOpen) {
        show("closed");
      }
      shutter()(photo);
    },
  };
}

/**
 * The way to the camera of the device for the photo of a cover: a button, and
 * where there is no camera, or the person refuses it, the choice of a photo of
 * the device. The viewfinder itself is `Viewfinder`.
 */
export function CoverCamera({ camera }: { readonly camera: Camera }): JSX.Element {
  const text = messages.value;
  if (camera.shown === "closed") {
    return <Button press={camera.open}>{text.coverPhotoAction}</Button>;
  }
  return (
    <div class="camera">
      <ChoosePhoto unavailable={text.cameraUnavailableHint} use={camera.chosen} />
      <Button press={camera.close}>{text.closeCameraAction}</Button>
    </div>
  );
}
