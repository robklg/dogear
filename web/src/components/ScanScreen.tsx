import type { JSX } from "preact";
import { useLayoutEffect, useState } from "preact/hooks";

import type { Logic } from "../logic";
import { fill, messages } from "../messages";
import { ChoosePhoto, useCamera, Viewfinder, type Camera } from "./CoverCamera";
import { PageDetails } from "./PageDetails";
import { PageStrip } from "./PageStrip";
import { Button } from "./ui/Button";
import { ScreenFrame } from "./ui/ScreenFrame";

// The viewfinder is a child of the screen itself, so it takes the window as the camera for a cover does.
function PageCamera({ camera, shots }: { readonly camera: Camera; readonly shots: number }): JSX.Element {
  const text = messages.value;
  if (camera.shown === "viewfinder") {
    return (
      <Viewfinder camera={camera} label={text.pageCameraLabel}>
        <p class="viewfinder-note">{text.scanNote}</p>
        {/* A new element for each photo, so that it flashes again. */}
        {shots === 0 ? null : <span key={shots} class="flash" />}
      </Viewfinder>
    );
  }
  return (
    <>
      <p class="hint">{text.scanHint}</p>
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
  const used = useCamera(logic.scanning.add, true);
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
  };
  // The camera is on when the screen shows, so a page is one tap.
  useLayoutEffect(used.open, []);
  const photos = logic.scanning.photos.value;
  const opened = logic.scanning.opened.value;
  return (
    <ScreenFrame
      title={text.scanTitle}
      primary={{
        label: text[logic.scanning.leaveLabel.value],
        act: () => {
          logic.reading.markScanned(true);
        },
      }}
    >
      <PageCamera camera={camera} shots={shots} />
      <PageStrip logic={logic} />
      {camera.shown === "viewfinder" ? (
        <Button press={camera.take} waiting={!camera.ready}>
          {text.takePhotoAction}
        </Button>
      ) : null}
      <p role="status">
        {photos.length === 0 ? "" : fill(text.wordsSoFar, { words: String(logic.scanning.words.value) })}
      </p>
      {opened === null ? null : <PageDetails key={opened.id} logic={logic} photo={opened} />}
    </ScreenFrame>
  );
}
