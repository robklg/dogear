import type { JSX } from "preact";
import { useId, useLayoutEffect, useRef, useState } from "preact/hooks";

import { startCamera, stopCamera, takeFrame } from "../camera";
import type { Logic } from "../logic";
import { messages } from "../messages";
import { Button } from "./ui/Button";
import { Icon } from "./ui/Icon";

type Search = Logic["books"]["search"];

/**
 * What the camera shows: nothing, the camera starting, the viewfinder, or the
 * choice of a photo where the camera cannot be used.
 */
export type Shown = "closed" | "starting" | "viewfinder" | "choosing";

function ChoosePhoto({
  search,
  done,
}: {
  readonly search: Search;
  readonly done: () => void;
}): JSX.Element {
  const text = messages.value;
  const id = useId();
  const hint = `${id}-hint`;
  return (
    <div class="field">
      <p id={hint} class="hint">
        {text.cameraUnavailableHint}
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
            done();
            void search.searchPhoto(file);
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
export function Viewfinder({ camera }: { readonly camera: Camera }): JSX.Element {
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
          autoPlay playsInline muted aria-label={text.coverCameraLabel} onClick={camera.take}
          onLoadedData={camera.framed}
        />
      )}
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
  /** Take the photo of the picture, stop the camera and search with the photo. */
  readonly take: () => void;
  readonly chosen: () => void;
}

/**
 * The state of the camera. The camera is on only while the viewfinder shows:
 * a photo, a close and a leave of the screen stop it.
 */
export function useCamera(search: Search): Camera {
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
    stopCamera(stream);
    setStream(null);
    setReady(false);
    show("closed");
    void photo.then((blob) => {
      if (blob === null) {
        show("choosing");
      } else {
        void search.searchPhoto(blob);
      }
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
    chosen: () => {
      show("closed");
    },
  };
}

/**
 * The way to the camera of the device for the photo of a cover: a button, and
 * where there is no camera, or the person refuses it, the choice of a photo of
 * the device. The viewfinder itself is `Viewfinder`.
 */
export function CoverCamera({ search, camera }: { readonly search: Search; readonly camera: Camera }): JSX.Element {
  const text = messages.value;
  if (camera.shown === "closed") {
    return <Button press={camera.open}>{text.coverPhotoAction}</Button>;
  }
  return (
    <div class="camera">
      <ChoosePhoto search={search} done={camera.chosen} />
      <Button press={camera.close}>{text.closeCameraAction}</Button>
    </div>
  );
}
