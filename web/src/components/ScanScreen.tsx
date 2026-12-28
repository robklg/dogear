import type { JSX } from "preact";
import { useLayoutEffect, useState } from "preact/hooks";

import type { Logic, Sentence } from "../logic";
import { fill, messages, sayOf, type MessageKey } from "../messages";
import { useCamera, Viewfinder, type Camera, type CameraProblem } from "./CoverCamera";
import { GapDetails, PageDetails } from "./PageDetails";
import { PageStrip } from "./PageStrip";
import { readOnOf } from "./read-on";
import { Button } from "./ui/Button";
import { FileButton } from "./ui/FileButton";
import { ScreenFrame } from "./ui/ScreenFrame";

const PROBLEMS: Readonly<Record<CameraProblem, MessageKey>> = {
  refused: "cameraRefusedPages",
  missing: "cameraMissingPages",
  failed: "cameraFailedPages",
};

/** Under the picture: what the camera asks for, else where the reader started, else what to photograph. */
function ViewfinderNote({ logic }: { readonly logic: Logic }): JSX.Element {
  const asked = logic.scanning.viewfinderNote.value;
  const start = logic.bookmarks.startNote.value;
  const note: Sentence = asked ?? start ?? { message: "scanNote", values: {} };
  return (
    <p class="viewfinder-note" aria-live="polite">
      {sayOf(note)}
    </p>
  );
}

/** What the screen says while the viewfinder is closed. */
function Hint({ logic }: { readonly logic: Logic }): JSX.Element {
  const asked = logic.scanning.viewfinderNote.value;
  return (
    <p class="hint" aria-live="polite">
      {asked === null ? messages.value.scanHint : sayOf(asked)}
    </p>
  );
}

/** Why the camera cannot be used. The region stays while it is empty, also beside the viewfinder. */
function Problem({ camera }: { readonly camera: Camera }): JSX.Element {
  return <p role="status">{camera.shown === "unavailable" ? messages.value[PROBLEMS[camera.problem]] : ""}</p>;
}

/** On which page the reading session likely started, where neither the viewfinder nor a page asked for says so. */
function Start({ logic, camera }: { readonly logic: Logic; readonly camera: Camera }): JSX.Element | null {
  const start = logic.bookmarks.startNote.value;
  const isSaid = camera.shown === "viewfinder" || logic.scanning.viewfinderNote.value !== null;
  return start === null || isSaid ? null : <p class="hint">{sayOf(start)}</p>;
}

/** What to do with a marked photo, or which pages seem to be missing. The region stays while it is empty. */
function Marked({ logic }: { readonly logic: Logic }): JSX.Element {
  const note = logic.scanning.cameraNote.value;
  return <p role="status">{note === null ? "" : sayOf(note)}</p>;
}

/** The panel of the photo or the missing place that the reader looks at. */
function Opened({ logic, ask }: { readonly logic: Logic; readonly ask: () => void }): JSX.Element {
  const photo = logic.scanning.opened.value;
  const gap = logic.scanning.openedGap.value;
  return (
    <>
      {photo === null ? null : <PageDetails key={photo.thumbnailId} logic={logic} photo={photo} ask={ask} />}
      {gap === null ? null : <GapDetails key={gap.id} logic={logic} gap={gap} ask={ask} />}
    </>
  );
}

// The viewfinder is a child of the screen itself, so it takes the window as the camera for a cover does.
function PageCamera({
  logic,
  camera,
  shots,
}: {
  readonly logic: Logic;
  readonly camera: Camera;
  readonly shots: number;
}): JSX.Element {
  if (camera.shown !== "viewfinder") {
    return <Hint logic={logic} />;
  }
  return (
    <Viewfinder camera={camera} label={messages.value.pageCameraLabel} note={<ViewfinderNote logic={logic} />}>
      {/* A new element for each photo, so that it flashes again. */}
      {shots === 0 ? null : <span key={shots} class="flash" />}
    </Viewfinder>
  );
}

/**
 * The camera and the photos of the device, side by side in every state of the
 * camera. The choice of a photo keeps its place, so that a file dialog that is
 * open while the camera fails still gives its photos.
 */
function Ways({ camera }: { readonly camera: Camera }): JSX.Element {
  const text = messages.value;
  return (
    <div class="camera-ways">
      {camera.shown === "viewfinder" ? (
        <Button press={camera.take} waiting={!camera.ready}>
          {text.takePhotoAction}
        </Button>
      ) : (
        <Button press={camera.open} waiting={camera.shown === "starting"}>
          {text.openCameraAction}
        </Button>
      )}
      <FileButton
        label={text.choosePhotoLabel}
        multiple
        choose={(files) => {
          files.forEach(camera.chosen);
        }}
      />
    </div>
  );
}

export function ScanScreen({ logic }: { readonly logic: Logic }): JSX.Element {
  const text = messages.value;
  const [shots, setShots] = useState(0);
  const used = useCamera(logic.scanning.shutter, true);
  // The flash starts at the press, before the picture is encoded.
  const camera: Camera = {
    ...used,
    take: () => {
      setShots((taken) => taken + Number(used.ready));
      used.take();
    },
    close: () => {
      logic.scanning.stopRetaking();
      used.close();
    },
  };
  // A photo that the camera asks for needs the camera. Only a press opens it, in the press itself.
  const ask = (): void => {
    if (camera.shown === "closed" || camera.shown === "unavailable") {
      camera.open();
    }
  };
  // A viewfinder that shows again, by a press or by itself, has taken nothing yet.
  useLayoutEffect(() => {
    if (used.shown !== "viewfinder") {
      setShots(0);
    }
  }, [used.shown]);
  // The camera is on when the screen shows, so a page is one tap.
  useLayoutEffect(used.open, []);
  useLayoutEffect(() => logic.scanning.stopRetaking, []);
  return (
    <ScreenFrame
      title={text.scanTitle}
      later={logic.view.finishLater}
      readOn={readOnOf(logic)}
      primary={{
        label: text[logic.scanning.leaveLabel.value],
        act: () => {
          logic.reading.markScanned(true);
        },
      }}
    >
      <PageCamera logic={logic} camera={camera} shots={shots} />
      <Problem camera={camera} />
      <Start logic={logic} camera={camera} />
      <PageStrip logic={logic} />
      <Ways camera={camera} />
      <p role="status">
        {logic.scanning.counted.value ?fill(text.wordsSoFar, { words: String(logic.scanning.words.value) }) : ""}
      </p>
      <Marked logic={logic} />
      <Opened logic={logic} ask={ask} />
    </ScreenFrame>
  );
}
