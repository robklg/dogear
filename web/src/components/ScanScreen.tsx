import type { JSX } from "preact";
import { useLayoutEffect, useState } from "preact/hooks";

import type { Logic, PagePhoto } from "../logic";
import { fill, messages } from "../messages";
import { ChoosePhoto, useCamera, Viewfinder, type Camera } from "./CoverCamera";
import { PageDetails } from "./PageDetails";
import { PageStrip } from "./PageStrip";
import { Button } from "./ui/Button";
import { ScreenFrame } from "./ui/ScreenFrame";

/** What to photograph: the photo that is taken again, or else what the screen asks for. */
function Note({
  look,
  retaking,
  otherwise,
}: {
  readonly look: "viewfinder-note" | "hint";
  readonly retaking: PagePhoto | null;
  readonly otherwise: string;
}): JSX.Element {
  return (
    <p class={look} aria-live="polite">
      {retaking === null ? otherwise : fill(messages.value.retakeNote, { number: retaking.nth })}
    </p>
  );
}

/** What to do with a marked photo. The region stays while it is empty. */
function Marked({ logic }: { readonly logic: Logic }): JSX.Element {
  return <p role="status">{logic.scanning.retakeNotice.value === null ? "" : messages.value.retakeHint}</p>;
}

// The viewfinder is a child of the screen itself, so it takes the window as the camera for a cover does.
function PageCamera({
  camera,
  shots,
  retaking,
}: {
  readonly camera: Camera;
  readonly shots: number;
  /** The photo that is taken again, or null. */
  readonly retaking: PagePhoto | null;
}): JSX.Element {
  const text = messages.value;
  if (camera.shown === "viewfinder") {
    return (
      <Viewfinder camera={camera} label={text.pageCameraLabel}>
        <Note look="viewfinder-note" retaking={retaking} otherwise={text.scanNote} />
        {/* A new element for each photo, so that it flashes again. */}
        {shots === 0 ? null : <span key={shots} class="flash" />}
      </Viewfinder>
    );
  }
  return (
    <>
      <Note look="hint" retaking={retaking} otherwise={text.scanHint} />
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
  const retaking = logic.scanning.retaking.value;
  const isRetaking = retaking !== null;
  // A photo that is taken again needs the camera too.
  useLayoutEffect(() => {
    if (isRetaking && camera.shown === "closed") {
      camera.open();
    }
  }, [isRetaking]);
  const opened = logic.scanning.opened.value;
  return (
    <ScreenFrame
      title={text.scanTitle}
      later={logic.view.finishLater}
      primary={{
        label: text[logic.scanning.leaveLabel.value],
        act: () => {
          logic.reading.markScanned(true);
        },
      }}
    >
      <PageCamera camera={camera} shots={shots} retaking={retaking} />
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
      {opened === null ? null : <PageDetails key={opened.id} logic={logic} photo={opened} />}
    </ScreenFrame>
  );
}
