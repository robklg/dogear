import type { JSX } from "preact";
import { useLayoutEffect } from "preact/hooks";

import type { Logic } from "../logic";
import { fill, messages, sayOf } from "../messages";
import type { Camera } from "./CoverCamera";
import { PageViewfinder, Problem, usePageCamera } from "./PageCamera";
import { GapDetails, PageDetails } from "./PageDetails";
import { PageStrip } from "./PageStrip";
import { readOnOf } from "./read-on";
import { Button } from "./ui/Button";
import { FileButton } from "./ui/FileButton";
import { ScreenFrame } from "./ui/ScreenFrame";

/** What the screen says while the viewfinder is closed. */
function Hint({ logic }: { readonly logic: Logic }): JSX.Element {
  const asked = logic.scanning.viewfinderNote.value;
  return (
    <p class="hint" aria-live="polite">
      {asked === null ? messages.value.scanHint : sayOf(asked)}
    </p>
  );
}

/** The likely next page or the page of the start, where neither the viewfinder nor a page asked for says it. */
function Start({ logic, camera }: { readonly logic: Logic; readonly camera: Camera }): JSX.Element | null {
  const note = logic.pageNote.value;
  const isSaid = camera.shown === "viewfinder" || logic.scanning.viewfinderNote.value !== null;
  return note === null || isSaid ? null : <p class="hint">{sayOf(note)}</p>;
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
  const { camera, shots } = usePageCamera(logic.scanning.shutter, logic.scanning.stopRetaking);
  // A photo that the camera asks for needs the camera. Only a press opens it, in the press itself.
  const ask = (): void => {
    if (camera.shown === "closed" || camera.shown === "unavailable") {
      camera.open();
    }
  };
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
      {camera.shown === "viewfinder" ? (
        <PageViewfinder logic={logic} camera={camera} shots={shots} />
      ) : (
        <Hint logic={logic} />
      )}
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
