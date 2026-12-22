import type { JSX } from "preact";
import { useId, useLayoutEffect, useRef, useState } from "preact/hooks";

import { startCamera, stopCamera, takeFrame } from "../camera";
import type { Logic } from "../logic";
import { messages } from "../messages";
import { Button } from "./ui/Button";

type Search = Logic["books"]["search"];

/**
 * What the camera shows: nothing, the camera starting, the viewfinder, or the
 * choice of a photo where the camera cannot be used.
 */
type Shown = "closed" | "starting" | "viewfinder" | "choosing";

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

/** The live picture of the camera, and the way to take a photo of it. */
function Viewfinder({
  stream,
  take,
}: {
  readonly stream: MediaStream;
  readonly take: (frame: HTMLVideoElement) => void;
}): JSX.Element {
  const text = messages.value;
  const video = useRef<HTMLVideoElement | null>(null);
  // A layout effect runs at once, so the picture does not wait for the page to run its effects.
  useLayoutEffect(() => {
    if (video.current !== null) {
      video.current.srcObject = stream;
    }
  }, [stream]);
  return (
    <>
      <video
        ref={video}
        autoPlay
        playsInline
        muted
        aria-label={text.coverCameraLabel}
      />
      <Button
        press={() => {
          if (video.current !== null) {
            take(video.current);
          }
        }}
      >
        {text.takePhotoAction}
      </Button>
    </>
  );
}

interface Camera {
  readonly shown: Shown;
  readonly stream: MediaStream | null;
  readonly open: () => void;
  readonly close: () => void;
  readonly take: (frame: HTMLVideoElement) => void;
  readonly chosen: () => void;
}

/**
 * The state of the camera. The camera is on only while the viewfinder shows:
 * a photo, a close and a leave of the screen stop it.
 */
function useCamera(search: Search): Camera {
  const [shown, show] = useState<Shown>("closed");
  const [stream, setStream] = useState<MediaStream | null>(null);
  // Counts the openings and closings, so that a camera that starts late for a reader who closed the viewfinder is stopped.
  const opening = useRef(0);
  const held = useRef<MediaStream | null>(null);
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
    show("closed");
  }

  function take(frame: HTMLVideoElement): void {
    const photo = takeFrame(frame);
    stopCamera(stream);
    setStream(null);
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
    open,
    close,
    take,
    chosen: () => {
      show("closed");
    },
  };
}

/**
 * The camera of the device for the photo of a cover. Where there is no
 * camera, or the person refuses it, a reader chooses a photo of the device.
 */
export function CoverCamera({
  search,
}: {
  readonly search: Search;
}): JSX.Element {
  const text = messages.value;
  const { shown, stream, open, close, take, chosen } = useCamera(search);
  if (shown === "closed") {
    return <Button press={open}>{text.coverPhotoAction}</Button>;
  }
  return (
    <div class="camera">
      {stream === null ? null : <Viewfinder stream={stream} take={take} />}
      {shown === "choosing" ? (
        <ChoosePhoto search={search} done={chosen} />
      ) : null}
      <Button press={close}>{text.closeCameraAction}</Button>
    </div>
  );
}
