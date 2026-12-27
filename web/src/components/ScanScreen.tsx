import type { JSX } from "preact";
import { useLayoutEffect, useState } from "preact/hooks";

import type { CameraNote, Logic } from "../logic";
import { fill, messages } from "../messages";
import { ChoosePhoto, useCamera, Viewfinder, type Camera } from "./CoverCamera";
import { GapDetails, PageDetails } from "./PageDetails";
import { PageStrip } from "./PageStrip";
import { readOnOf } from "./read-on";
import { Button } from "./ui/Button";
import { ScreenFrame } from "./ui/ScreenFrame";

/** What to photograph: what the camera asks for, or else what the screen asks for. */
function Note({
  look,
  asked,
  otherwise,
}: {
  readonly look: "viewfinder-note" | "hint";
  readonly asked: CameraNote | null;
  readonly otherwise: string;
}): JSX.Element {
  return (
    <p class={look} aria-live="polite">
      {asked === null ? otherwise : fill(messages.value[asked.message], asked.values)}
    </p>
  );
}

/** What to do with a marked photo, or which pages seem to be missing. The region stays while it is empty. */
function Marked({ logic }: { readonly logic: Logic }): JSX.Element {
  const note = logic.scanning.cameraNote.value;
  return <p role="status">{note === null ? "" : fill(messages.value[note.message], note.values)}</p>;
}

/** The panel of the photo or the missing place that the reader looks at. */
function Opened({ logic }: { readonly logic: Logic }): JSX.Element {
  const photo = logic.scanning.opened.value;
  const gap = logic.scanning.openedGap.value;
  return (
    <>
      {photo === null ? null : <PageDetails key={photo.id} logic={logic} photo={photo} />}
      {gap === null ? null : <GapDetails key={gap.id} logic={logic} gap={gap} />}
    </>
  );
}

// The viewfinder is a child of the screen itself, so it takes the window as the camera for a cover does.
function PageCamera({
  camera,
  shots,
  asked,
}: {
  readonly camera: Camera;
  readonly shots: number;
  /** The photo that the camera asks for, or null. */
  readonly asked: CameraNote | null;
}): JSX.Element {
  const text = messages.value;
  if (camera.shown === "viewfinder") {
    return (
      <Viewfinder camera={camera} label={text.pageCameraLabel}>
        <Note look="viewfinder-note" asked={asked} otherwise={text.scanNote} />
        {/* A new element for each photo, so that it flashes again. */}
        {shots === 0 ? null : <span key={shots} class="flash" />}
      </Viewfinder>
    );
  }
  return (
    <>
      <Note look="hint" asked={asked} otherwise={text.scanHint} />
      {camera.shown === "choosing" ? (
        <ChoosePhoto unavailable={text.cameraUnavailablePages} use={camera.chosen} />
      ) : (
        <Button press={camera.open} waiting={camera.shown === "starting"}>
          {text.openCameraAction}
        </Button>
      )}
    </>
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
    // A camera that opens again has taken nothing yet.
    open: () => {
      setShots(0);
      used.open();
    },
    close: () => {
      logic.scanning.stopRetaking();
      used.close();
    },
  };
  // The camera is on when the screen shows, so a page is one tap.
  useLayoutEffect(used.open, []);
  useLayoutEffect(() => logic.scanning.stopRetaking, []);
  const asked = logic.scanning.viewfinderNote.value;
  const isAsked = asked !== null;
  // A photo that the camera asks for needs the camera.
  useLayoutEffect(() => {
    if (isAsked && camera.shown === "closed") {
      camera.open();
    }
  }, [isAsked]);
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
      <PageCamera camera={camera} shots={shots} asked={asked} />
      <PageStrip logic={logic} />
      {camera.shown === "viewfinder" ? (
        <Button press={camera.take} waiting={!camera.ready}>
          {text.takePhotoAction}
        </Button>
      ) : null}
      <p role="status">
        {logic.scanning.counted.value ?fill(text.wordsSoFar, { words: String(logic.scanning.words.value) }) : ""}
      </p>
      <Marked logic={logic} />
      <Opened logic={logic} />
    </ScreenFrame>
  );
}
