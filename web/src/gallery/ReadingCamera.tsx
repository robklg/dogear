// The button and the camera for pages of the reading screen in their states.
import type { ComponentChildren, JSX } from "preact";

import { BeingRead } from "../components/ui/BeingRead";
import { Button } from "../components/ui/Button";
import { Cover } from "../components/ui/Cover";
import { FileButton } from "../components/ui/FileButton";
import { Figure } from "../components/ui/Figure";
import { Icon } from "../components/ui/Icon";
import { ScreenFrame } from "../components/ui/ScreenFrame";
import { fill } from "../messages";
import { en, type Messages } from "../messages/en";
import { nl } from "../messages/nl";
import { drawnPage, showNewest } from "./Scan";

const nothing = (): void => undefined;
const portrait = drawnPage(150, 200);
const wide = drawnPage(200, 150);

function CameraButton({ count, name }: { readonly count: number; readonly name: string }): JSX.Element {
  return (
    <Button variant="icon" name={name} press={nothing}>
      <Icon name="camera" />
      {count === 0 ? null : <span>{count}</span>}
    </Button>
  );
}

function Frame({
  name,
  title,
  primary,
  children,
}: {
  readonly name: string;
  readonly title: string;
  readonly primary: string;
  readonly children: ComponentChildren;
}): JSX.Element {
  return (
    <div class="window" data-sample={name}>
      <ScreenFrame title={title} theme="dark" primary={{ label: primary, act: nothing }}>
        {children}
      </ScreenFrame>
    </div>
  );
}

/** The reading screen with the button, with its timer running or paused. */
function Reading({ name, count }: { readonly name: string; readonly count: number }): JSX.Element {
  const isPaused = count > 0;
  const label = count === 0 ? en.photographPagesLabel : fill(en.photographPagesCounted, { count: String(count) });
  return (
    <Frame
      name={name}
      title={isPaused ? en.pausedTitle : en.readingTitle}
      primary={isPaused ? en.readOnAction : en.stopReadingAction}
    >
      <div class="session-book">
        <Cover url={null} title="The Fox and the Crow" bookId="gallery" />
        <p class="about">The Fox and the Crow</p>
      </div>
      <div class="timer">
        <Figure value="12:00" />
        <p class="hint">{isPaused ? en.pausedHint : en.readingPutDown}</p>
        <div class="timer-actions">
          <Button press={nothing}>{isPaused ? en.stopReadingAction : en.pauseAction}</Button>
          <CameraButton count={count} name={label} />
        </div>
      </div>
    </Frame>
  );
}

function Row({
  count,
  label,
  awaited,
}: {
  readonly count: number;
  readonly label: string;
  /** The word on the last photo, where its answer is awaited. */
  readonly awaited?: string;
}): JSX.Element {
  return (
    <ol ref={showNewest} class="page-strip" aria-label={label}>
      {Array.from({ length: count }, (_, place) => (
        <li key={place}>
          <span class="page-thumb">
            <img src={place % 2 === 0 ? portrait : wide} alt="" />
            {awaited !== undefined && place === count - 1 ? <BeingRead label={awaited} /> : null}
          </span>
        </li>
      ))}
    </ol>
  );
}

interface OpenProps {
  readonly name: string;
  /** The label of the row, which differs between the samples. */
  readonly row: string;
  readonly note: string;
  readonly request?: { readonly sentence: string; readonly action: string };
  readonly messages?: Messages;
  /** Whether the answer of the last photo is awaited. */
  readonly isAwaited?: boolean;
}

/** The open camera, with three photos taken. */
function Open({ name, row, note, request, messages = en, isAwaited = false }: OpenProps): JSX.Element {
  return (
    <Frame name={name} title={messages.readingCameraTitle} primary={messages.takePhotoAction}>
      <div class="viewfinder">
        <div class="viewfinder-picture">
          <img src={portrait} alt="" />
          <button type="button" class="close-camera" aria-label={messages.closeCameraIcon}>
            <Icon name="close" />
          </button>
        </div>
        <p class="viewfinder-note">{note}</p>
      </div>
      <div>
        {request === undefined ? null : (
          <div class="retake-request">
            <img src={wide} alt="" />
            <p>{request.sentence}</p>
            <Button press={nothing}>{request.action}</Button>
          </div>
        )}
      </div>
      <Row count={3} label={row} {...(isAwaited ? { awaited: messages.readingTag } : {})} />
      <div class="camera-ways">
        <Button press={nothing}>{messages.readOnAction}</Button>
      </div>
    </Frame>
  );
}

export function ReadingCameraSamples(): JSX.Element {
  return (
    <>
      <Reading name="reading-camera-button" count={0} />
      <Reading name="reading-camera-counted" count={3} />
      <Open name="reading-camera-open" row="Photos while reading" note="Page 18 likely comes next." isAwaited />
      <Open
        name="reading-camera-request"
        row="Photos with a request"
        note="Page 18 likely comes next."
        request={{ sentence: "Page 13 is better taken again.", action: en.retakeAction }}
      />
      <Open
        name="reading-camera-retaking"
        row="Photos while one is taken again"
        note="Take a new photo of page 13."
        request={{ sentence: "Page 13 is better taken again.", action: en.cancelPartAction }}
      />
      <Frame name="reading-camera-failed" title={en.readingCameraTitle} primary={en.openCameraAction}>
        <p>{en.cameraRefusedPages}</p>
        <Row count={1} label="Photos beside a camera that failed" />
        <div class="camera-ways">
          <Button press={nothing}>{en.readOnAction}</Button>
          <FileButton label={en.choosePhotoLabel} multiple choose={nothing} />
        </div>
      </Frame>
      <Open
        name="reading-camera-dutch"
        row="The longest texts"
        note={fill(nl.nextPageNote, { page: "112" })}
        request={{ sentence: nl.rejectionPageNotRecognised, action: nl.retakeAction }}
        messages={nl}
        isAwaited
      />
    </>
  );
}
