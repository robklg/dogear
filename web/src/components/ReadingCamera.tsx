// The camera for pages while the reader reads (SCAN-057). A photo shows only
// that it was taken and whether its answer is awaited (SCAN-059).
import type { JSX } from "preact";
import { useLayoutEffect, useRef } from "preact/hooks";

import type { Logic, ReadingCamera as ReadingCameraLogic } from "../logic";
import { fill, messages, sayOf } from "../messages";
import { PageViewfinder, Problem, usePageCamera } from "./PageCamera";
import { BeingRead } from "./ui/BeingRead";
import { Button } from "./ui/Button";
import { FileButton } from "./ui/FileButton";
import { ScreenFrame } from "./ui/ScreenFrame";
import { usePicture } from "./usePicture";

/** The photo that is asked for, what is said of it, and the button that takes it again or ends that. */
function Asked({
  logic,
  request,
}: {
  readonly logic: Logic;
  readonly request: NonNullable<ReadingCameraLogic["request"]["value"]>;
}): JSX.Element {
  const text = messages.value;
  const url = usePicture(request.image);
  const { takeAgain, cancelRetake } = logic.readingCamera;
  const way = request.isChosen
    ? { label: text.cancelPartAction, press: cancelRetake }
    : { label: text.retakeAction, press: takeAgain };
  return (
    <div class="retake-request">
      {request.image === null ? null : <img src={url} alt="" />}
      <p>{sayOf(request.sentence)}</p>
      <Button press={way.press}>{way.label}</Button>
    </div>
  );
}

/** The request to take an earlier photo again. The region stays while it is empty. */
function Request({ logic }: { readonly logic: Logic }): JSX.Element {
  const request = logic.readingCamera.request.value;
  return <div role="status">{request === null ? null : <Asked logic={logic} request={request} />}</div>;
}

function Taken({ image, isAwaited }: { readonly image: Blob | null; readonly isAwaited: boolean }): JSX.Element {
  const url = usePicture(image);
  return (
    <li>
      <span class="page-thumb">
        {image === null ? null : <img src={url} alt="" />}
        {isAwaited ? <BeingRead label={messages.value.readingTag} /> : null}
      </span>
    </li>
  );
}

/** The photos of the reading session, the newest in sight, and how many there are for who does not see them. */
function Row({ logic }: { readonly logic: Logic }): JSX.Element {
  const text = messages.value;
  const photos = logic.readingCamera.taken.value;
  const list = useRef<HTMLOListElement | null>(null);
  useLayoutEffect(() => {
    if (list.current !== null) {
      list.current.scrollLeft = list.current.scrollWidth;
    }
  }, [photos.length]);
  return (
    <>
      <ol ref={list} class="page-strip" aria-label={text.pagePhotosLabel}>
        {photos.map((photo) => (
          <Taken key={photo.id} image={photo.image} isAwaited={photo.isAwaited} />
        ))}
      </ol>
      <p role="status" class="visually-hidden">
        {photos.length === 0 ? "" : fill(text.photosTaken, { count: String(photos.length) })}
      </p>
    </>
  );
}

export function ReadingCamera({ logic }: { readonly logic: Logic }): JSX.Element {
  const text = messages.value;
  // The close of the viewfinder is the close of the whole view.
  const { camera, shots } = usePageCamera(logic.readingCamera.shutter, logic.readingCamera.close);
  const isLive = camera.shown === "viewfinder";
  return (
    <ScreenFrame
      title={text.readingCameraTitle}
      theme="dark"
      primary={
        isLive
          ? { label: text.takePhotoAction, act: camera.take, waiting: !camera.ready }
          : { label: text.openCameraAction, act: camera.open, waiting: camera.shown === "starting" }
      }
    >
      {isLive ? <PageViewfinder logic={logic} camera={camera} shots={shots} /> : null}
      <Problem camera={camera} />
      <Request logic={logic} />
      <Row logic={logic} />
      <div class="camera-ways">
        <Button press={camera.close}>{text[logic.readingCamera.closeLabel.value]}</Button>
        {camera.shown === "unavailable" ? (
          <FileButton
            label={text.choosePhotoLabel}
            multiple
            choose={(files) => {
              files.forEach(camera.chosen);
            }}
          />
        ) : null}
      </div>
    </ScreenFrame>
  );
}
