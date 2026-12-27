import type { ComponentChildren, JSX } from "preact";
import { useId, useLayoutEffect, useRef, useState } from "preact/hooks";

import { startCamera, stopCamera, takeFrame, watchCamera } from "../camera";
import { messages } from "../messages";
import { Button } from "./ui/Button";
import { FileButton } from "./ui/FileButton";
import { Icon } from "./ui/Icon";

/** How long a camera may take to answer, and then to show its first picture. */
const START_LIMIT = 10_000;
/** A track is muted for a moment when the app comes back. */
const MUTE_LIMIT = 3_000;

/** What the camera shows: nothing, the camera starting, the viewfinder, or that it cannot be used. */
export type Shown = "closed" | "starting" | "viewfinder" | "unavailable";

/** Why the camera cannot be used: it was not allowed, there is none, or it gives no picture. */
export type CameraProblem = "refused" | "missing" | "failed";

/** The choice of a photo of the device, where the camera cannot be used. */
function ChoosePhoto({
  unavailable,
  use,
}: {
  /** What to say about the camera. */
  readonly unavailable: string;
  readonly use: (photo: Blob) => void;
}): JSX.Element {
  const hint = `${useId()}-hint`;
  return (
    <div class="field">
      <p id={hint} class="hint">
        {unavailable}
      </p>
      <FileButton
        label={messages.value.choosePhotoLabel}
        multiple={false}
        describedBy={hint}
        choose={([file]) => {
          if (file !== undefined) {
            use(file);
          }
        }}
      />
    </div>
  );
}

/**
 * The live picture of the camera, whole, in the space that it is given. A tap
 * on the picture takes the photo, and a button on it closes the camera.
 */
export function Viewfinder({
  camera,
  label,
  note,
  children,
}: {
  readonly camera: Camera;
  /** The accessible name of the picture. */
  readonly label: string;
  /** The line of help under the picture. */
  readonly note?: ComponentChildren;
  /** What lies over the picture. */
  readonly children?: ComponentChildren;
}): JSX.Element {
  const text = messages.value;
  const { stream, frame } = camera;
  // A layout effect runs at once, so the picture does not wait for the page to run its effects.
  useLayoutEffect(() => {
    // Captured, because the ref is empty by the time the picture goes.
    const video = frame.current;
    if (video === null) {
      return undefined;
    }
    video.srcObject = stream;
    return () => {
      video.srcObject = null;
    };
  }, [stream, frame]);
  return (
    <div class="viewfinder">
      <div class="viewfinder-picture">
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
      {note}
    </div>
  );
}

export interface Camera {
  readonly shown: Shown;
  /** Why the camera cannot be used, while that shows. */
  readonly problem: CameraProblem;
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

type Timer = ReturnType<typeof setTimeout> | undefined;

/**
 * The state of the camera. The camera is on only while the viewfinder shows:
 * a close and a leave of the screen stop it, and so does a photo unless the
 * camera stays open for the next one. A camera that stays muted keeps its
 * stream, so that the viewfinder can come back by itself.
 */
export function useCamera(shutter: () => (photo: Blob | null) => void, stayOpen = false): Camera {
  const [shown, show] = useState<Shown>("closed");
  const [problem, setProblem] = useState<CameraProblem>("failed");
  const [stream, setStream] = useState<MediaStream | null>(null);
  const [ready, setReady] = useState(false);
  // Counts the openings and closings, so that a camera that starts late for a reader who closed the viewfinder is stopped.
  const opening = useRef(0);
  const held = useRef<MediaStream | null>(null);
  const frame = useRef<HTMLVideoElement | null>(null);
  // Runs from the opening to the answer of the camera, and then to its first picture.
  const startTimer = useRef<Timer>(undefined);
  const muteTimer = useRef<Timer>(undefined);
  const isMutedOut = useRef(false);

  function endTimers(): void {
    clearTimeout(startTimer.current);
    clearTimeout(muteTimer.current);
    muteTimer.current = undefined;
    isMutedOut.current = false;
  }

  /** The picture lets go of the stream before its tracks stop, or WebKit holds the camera. */
  function stopStream(): void {
    if (frame.current !== null) {
      frame.current.srcObject = null;
    }
    stopCamera(held.current);
    held.current = null;
  }

  // A layout effect runs at once, so the camera does not stay on while the page waits to run its effects.
  useLayoutEffect(
    () => () => {
      opening.current += 1;
      endTimers();
      stopStream();
    },
    [],
  );

  /** End the current opening and everything that it holds. */
  function end(): void {
    opening.current += 1;
    endTimers();
    stopStream();
    setStream(null);
    setReady(false);
  }

  function giveUp(why: CameraProblem): void {
    setProblem(why);
    show("unavailable");
  }

  function fail(why: CameraProblem): void {
    end();
    giveUp(why);
  }

  function awaitPicture(): void {
    clearTimeout(startTimer.current);
    startTimer.current = setTimeout(() => {
      fail("failed");
    }, START_LIMIT);
  }

  function mute(muted: boolean): void {
    if (muted) {
      muteTimer.current ??= setTimeout(() => {
        isMutedOut.current = true;
        clearTimeout(startTimer.current);
        setReady(false);
        giveUp("failed");
      }, MUTE_LIMIT);
      return;
    }
    clearTimeout(muteTimer.current);
    muteTimer.current = undefined;
    if (isMutedOut.current) {
      isMutedOut.current = false;
      setReady(false);
      show("viewfinder");
      awaitPicture();
    }
  }

  function open(): void {
    end();
    const mine = opening.current;
    show("starting");
    // The stream of a late answer still opens the viewfinder, so the opening stays.
    startTimer.current = setTimeout(() => {
      giveUp("failed");
    }, START_LIMIT);
    void startCamera(() => mine === opening.current).then((start) => {
      if (mine !== opening.current) {
        if (start.kind === "started") {
          stopCamera(start.stream);
        }
        return;
      }
      clearTimeout(startTimer.current);
      if (start.kind !== "started") {
        giveUp(start.kind);
        return;
      }
      held.current = start.stream;
      setStream(start.stream);
      show("viewfinder");
      awaitPicture();
      watchCamera(start.stream, {
        ended: () => {
          fail("failed");
        },
        muted: mute,
      });
    });
  }

  function close(): void {
    end();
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
        fail("failed");
      }
      use(blob);
    });
  }

  return {
    shown,
    problem,
    stream,
    ready,
    framed: () => {
      // The picture has a frame, so nothing is waited for.
      clearTimeout(startTimer.current);
      setReady(true);
    },
    frame,
    open,
    close,
    take,
    chosen: (photo) => {
      // A camera that stays open goes on, also while it still starts.
      if (!stayOpen) {
        close();
      }
      shutter()(photo);
    },
  };
}

/**
 * The way to the camera of the device for the photo of a cover: a button, and
 * where the camera cannot be used, the choice of a photo of the device beside
 * the way back to the camera. The viewfinder itself is `Viewfinder`.
 */
export function CoverCamera({ camera }: { readonly camera: Camera }): JSX.Element {
  const text = messages.value;
  if (camera.shown === "closed") {
    return <Button press={camera.open}>{text.coverPhotoAction}</Button>;
  }
  return (
    <div class="camera">
      <ChoosePhoto unavailable={text.cameraUnavailableHint} use={camera.chosen} />
      <Button press={camera.open}>{text.openCameraAction}</Button>
      <Button press={camera.close}>{text.closeCameraAction}</Button>
    </div>
  );
}
