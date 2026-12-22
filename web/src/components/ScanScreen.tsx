import type { JSX } from "preact";
import { useLayoutEffect } from "preact/hooks";

import type { Logic } from "../logic";
import { fill, messages } from "../messages";
import { ChoosePhoto, useCamera, Viewfinder, type Camera } from "./CoverCamera";
import { PagePhotos } from "./PagePhotos";
import { Button } from "./ui/Button";
import { ScreenFrame } from "./ui/ScreenFrame";

function PageCamera({ camera }: { readonly camera: Camera }): JSX.Element {
  const text = messages.value;
  if (camera.shown === "viewfinder") {
    return (
      <div class="page-camera">
        <Viewfinder camera={camera} label={text.pageCameraLabel} />
        <Button press={camera.take} waiting={!camera.ready}>
          {text.takePhotoAction}
        </Button>
      </div>
    );
  }
  if (camera.shown === "choosing") {
    return <ChoosePhoto unavailable={text.cameraUnavailablePages} use={camera.chosen} />;
  }
  return (
    <Button press={camera.open} waiting={camera.shown === "starting"}>
      {text.openCameraAction}
    </Button>
  );
}

export function ScanScreen({ logic }: { readonly logic: Logic }): JSX.Element {
  const text = messages.value;
  const camera = useCamera(logic.scanning.add, true);
  // The camera is on when the screen shows, so a page is one tap.
  useLayoutEffect(camera.open, []);
  const photos = logic.scanning.photos.value;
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
      <p class="hint">{text.scanHint}</p>
      <PageCamera camera={camera} />
      <p role="status">
        {photos.length === 0 ? "" : fill(text.wordsSoFar, { words: String(logic.scanning.words.value) })}
      </p>
      <PagePhotos logic={logic} photos={photos} />
    </ScreenFrame>
  );
}
