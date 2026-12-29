// The screen of the photos of pages in its states, with a drawn page where the camera shows.
import type { ComponentChildren, JSX } from "preact";

import { RegionPanel } from "../components/RegionPanel";
import { BeingRead } from "../components/ui/BeingRead";
import { Button } from "../components/ui/Button";
import { FileButton } from "../components/ui/FileButton";
import { Icon } from "../components/ui/Icon";
import { ScreenFrame } from "../components/ui/ScreenFrame";
import { messages } from "../messages";
import { nl } from "../messages/nl";

const nothing = (): void => undefined;

/** A page with its edges and its number in the corners, so that a cut picture shows. */
export function drawnPage(width: number, height: number): string {
  const lines = Array.from(
    { length: Math.floor((height - 40) / 10) },
    (_, line) => `<path stroke="#444" stroke-width="3" d="M12 ${String(20 + line * 10)}h${String(width - 24)}"/>`,
  ).join("");
  return `data:image/svg+xml,${encodeURIComponent(
    // A size of its own, as a photo has, so that a picture that is not stretched fills its room.
    `<svg xmlns="http://www.w3.org/2000/svg" width="${String(width * 8)}" height="${String(height * 8)}" viewBox="0 0 ${String(width)} ${String(height)}">` +
      `<rect x="2" y="2" width="${String(width - 4)}" height="${String(height - 4)}" fill="#f4efe4" stroke="#2f5d62" stroke-width="4"/>` +
      `${lines}<text x="12" y="${String(height - 8)}" font-size="14">12</text>` +
      `<text x="${String(width - 28)}" y="${String(height - 8)}" font-size="14">13</text></svg>`,
  )}`;
}

const portrait = drawnPage(150, 200);
const wide = drawnPage(200, 150);

/** A row of photos shows the newest one, as the app scrolls it, so that a sample cuts off none of its state. */
export function showNewest(row: HTMLOListElement | null): void {
  if (row !== null) {
    row.scrollLeft = row.scrollWidth;
  }
}

interface Thumb {
  readonly name: string;
  /** Null while the photo waits to be made smaller. */
  readonly picture: string | null;
  readonly tag: string | null;
  readonly again?: boolean;
  /** It can still get a mark. */
  readonly provisional?: boolean;
}

function Strip({
  label,
  photos,
  reading = messages.value.readingTag,
}: {
  readonly label: string;
  readonly photos: readonly Thumb[];
  /** The word on a photo that is being read. */
  readonly reading?: string;
}): JSX.Element {
  return (
    <ol ref={showNewest} class="page-strip" aria-label={label}>
      {photos.map((photo) => (
        <li key={photo.name}>
          <button type="button" class="page-thumb" aria-label={photo.name}>
            {photo.picture === null ? null : <img src={photo.picture} alt="" />}
            {photo.tag === null ? (
              <BeingRead label={reading} />
            ) : (
              <span class="page-tag">
                {photo.again === true ? <Icon name="again" /> : null}
                {photo.tag}
                {photo.provisional === true ? <span class="dots" /> : null}
              </span>
            )}
          </button>
        </li>
      ))}
    </ol>
  );
}

const THUMBS: readonly Thumb[] = [
  { name: "Photo 1: not used", picture: portrait, tag: "Not used" },
  { name: "Photo 2: page 12", picture: portrait, tag: "12" },
  { name: "Photo 3: page 13 again", picture: wide, tag: "13 again?", again: true },
  { name: "Photo 4: reading", picture: null, tag: null },
];

const BEING_READ: readonly Thumb[] = [
  { name: "Photo 1: page 10", picture: portrait, tag: "10" },
  { name: "Photo 2: page 11, can still change", picture: wide, tag: "11", provisional: true },
  { name: "Photo 3: reading", picture: portrait, tag: null },
  { name: "Photo 4: page 13 again", picture: wide, tag: "13 again?", again: true },
];

const BEING_READ_DUTCH: readonly Thumb[] = [
  { name: "Foto 1: 214 woorden", picture: portrait, tag: "214 woorden", provisional: true },
  { name: "Foto 2: bladzijde 112–113", picture: wide, tag: "112–113", provisional: true },
  { name: "Foto 3: bezig met lezen", picture: portrait, tag: null },
];

/** The photos while some are read, in both languages, and the details of one that can still change. */
function BeingReadSamples(): JSX.Element {
  return (
    <>
      <Screen name="scan-being-read">
        <Strip label="Photos while one is read" photos={BEING_READ} />
        <Ways first={openCamera} />
      </Screen>
      <Screen name="scan-being-read-dutch">
        <Strip label="Photos while one is read, in Dutch" photos={BEING_READ_DUTCH} reading={nl.readingTag} />
        <Ways first={openCamera} />
      </Screen>
      <Panel name="scan-provisional-details" label="Photo 2">
        <img src={wide} alt="" />
        <p>Page 11.</p>
        <p>98 words.</p>
        <p>{messages.value.photoProvisional}</p>
        <div class="page-actions compact">
          <Button press={nothing}>{messages.value.selectPartAction}</Button>
          <Button press={nothing}>{messages.value.removePhoto}</Button>
          <Button press={nothing}>{messages.value.closePhoto}</Button>
        </div>
      </Panel>
    </>
  );
}

function Ways({ first }: { readonly first: ComponentChildren }): JSX.Element {
  return (
    <div class="camera-ways">
      {first}
      <FileButton label={messages.value.choosePhotoLabel} multiple choose={nothing} />
    </div>
  );
}

function Screen({ name, children }: { readonly name: string; readonly children: ComponentChildren }): JSX.Element {
  return (
    <div class="window" data-sample={name}>
      <ScreenFrame title="Show your pages" primary={{ label: "Done", act: nothing }}>
        {children}
      </ScreenFrame>
    </div>
  );
}

function OpenViewfinder({ picture, note }: { readonly picture: string; readonly note: string }): JSX.Element {
  return (
    <div class="viewfinder">
      <div class="viewfinder-picture">
        <img src={picture} alt="" />
        <button type="button" class="close-camera" aria-label="Close camera">
          <Icon name="close" />
        </button>
      </div>
      <p class="viewfinder-note">{note}</p>
    </div>
  );
}

const takePhoto = <Button press={nothing}>Take photo</Button>;
const openCamera = <Button press={nothing}>Open the camera</Button>;

const selection = { moveCorner: nothing, nudge: () => false, turn: nothing, use: nothing, cancel: nothing };

/** A panel in a frame of its own, which a transform makes the containing block of the fixed dialog. */
function Panel({
  name,
  label,
  children,
}: {
  readonly name: string;
  readonly label: string;
  readonly children: ComponentChildren;
}): JSX.Element {
  return (
    <div data-sample={name} style="position: relative; height: 34rem; overflow: hidden; transform: translateZ(0)">
      <dialog class="cover-view page-view" aria-label={label} open>
        {children}
      </dialog>
    </div>
  );
}

function RegionSamples(): JSX.Element {
  const text = messages.value;
  return (
    <>
      <Panel name="scan-region" label={text.selectPartLabel}>
        <RegionPanel url={wide} region={{ left: 0.1, top: 0.15, width: 0.8, height: 0.7 }} selecting={selection} />
      </Panel>
      <Panel name="scan-region-turned" label={text.selectPartLabel}>
        <RegionPanel url={portrait} region={{ left: 0, top: 0, width: 0.5, height: 1 }} selecting={selection} />
      </Panel>
      <Screen name="scan-turn">
        <Strip label="A photo to turn" photos={[{ name: "Photo 1: turn", picture: wide, tag: text.turnTag }]} />
        <Ways first={openCamera} />
        <p>{text.turnHint}</p>
      </Screen>
      <Panel name="scan-turn-details" label="Photo 1">
        <img src={wide} alt="" />
        <p>Page 12.</p>
        <p>98 words.</p>
        <p>{text.turnPhotoNote}</p>
        <div class="page-actions">
          <Button press={nothing}>{text.turnItAction}</Button>
          <Button press={nothing}>{text.acceptPhotoAction}</Button>
        </div>
        <div class="page-actions compact">
          <Button press={nothing}>{text.selectPartAction}</Button>
          <Button press={nothing}>{text.removePhoto}</Button>
          <Button press={nothing}>{text.closePhoto}</Button>
        </div>
      </Panel>
    </>
  );
}

export function ScanSamples(): JSX.Element {
  return (
    <>
      <Screen name="scan-portrait">
        <OpenViewfinder picture={portrait} note="You likely started at page 41." />
        <Strip label="Photos so far" photos={THUMBS} />
        <Ways first={takePhoto} />
        <p>Page 13 is better taken again. Tap its photo.</p>
      </Screen>
      <Screen name="scan-wide">
        <OpenViewfinder picture={wide} note="Take a new photo of page 13." />
        <Strip label="Photos beside a wide picture" photos={THUMBS.slice(0, 2)} />
        <Ways first={takePhoto} />
      </Screen>
      <Screen name="scan-closed">
        <p class="hint">{messages.value.scanHint}</p>
        <p class="hint">You likely started at page 41.</p>
        <Strip label="Photos while the camera is closed" photos={THUMBS} />
        <Ways first={openCamera} />
      </Screen>
      <Screen name="scan-failed">
        <p class="hint">{messages.value.scanHint}</p>
        <p>{messages.value.cameraRefusedPages}</p>
        <Strip label="Photos while the camera failed" photos={THUMBS.slice(0, 1)} />
        <Ways first={openCamera} />
      </Screen>
      <Screen name="scan-dutch">
        <Strip
          label="A long tag"
          photos={[{ name: "Foto 1: bladzijde 112–113 opnieuw", picture: wide, tag: "112–113 opnieuw?", again: true }]}
        />
        <div class="camera-ways">
          <Button press={nothing}>Camera openen</Button>
          <FileButton label="Kies een foto" multiple choose={nothing} />
        </div>
      </Screen>
      {/* A transform makes the frame the containing block of the fixed dialog. */}
      <div
        data-sample="scan-details"
        style="position: relative; height: 34rem; overflow: hidden; transform: translateZ(0)"
      >
        <dialog class="cover-view page-view" aria-label="Photo 3" open>
          <img src={wide} alt="" />
          <p>Page 13.</p>
          <p>98 words.</p>
          <p>The app uses page 13 of this photo.</p>
          <p>You have a better photo of page 12.</p>
          <p>A part of page 13 is missing.</p>
          <div class="page-actions">
            <Button press={nothing}>Take it again</Button>
            <Button press={nothing}>It's fine like this</Button>
          </div>
          <div class="page-actions compact">
            <Button press={nothing}>Select a part</Button>
            <Button press={nothing}>Remove</Button>
            <Button press={nothing}>Close</Button>
          </div>
        </dialog>
      </div>
      <BeingReadSamples />
      <RegionSamples />
    </>
  );
}
