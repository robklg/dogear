import type { JSX, RefObject } from "preact";
import { useRef } from "preact/hooks";

import type { Gap, Logic, PagePhoto, Selected } from "../logic";
import { fill, messages, sayOf } from "../messages";
import { PanelDialog } from "./PanelDialog";
import { RegionPanel } from "./RegionPanel";
import { Button } from "./ui/Button";
import { usePicture } from "./usePicture";

/** What the reader can do about a photo that is better taken again. */
function Retake({
  logic,
  photo,
  ask,
}: {
  readonly logic: Logic;
  readonly photo: PagePhoto;
  /** Open the camera, where it is not open. */
  readonly ask: () => void;
}): JSX.Element | null {
  const text = messages.value;
  return photo.mark === null ? null : (
    <div class="page-actions">
      <Button
        press={() => {
          logic.scanning.retake(photo.id);
          ask();
        }}
      >
        {text.retakeAction}
      </Button>
      <Button
        press={() => {
          logic.scanning.accept(photo.id);
        }}
      >
        {text.acceptPhotoAction}
      </Button>
    </div>
  );
}

/** The picture of a photo, once it has one. */
function Picture({ url }: { readonly url: string }): JSX.Element | null {
  return url === "" ? null : <img src={url} alt="" />;
}

/** What is said of the pages of a photo, one sentence each, and that it can still change. */
function Notes({ photo }: { readonly photo: PagePhoto }): JSX.Element {
  return (
    <>
      {photo.notes.map((note) => {
        const said = sayOf(note);
        return <p key={said}>{said}</p>;
      })}
      {photo.isProvisional ? <p>{messages.value.photoProvisional}</p> : null}
    </>
  );
}

/** What the reader can do about a photo of which the text does not stand upright. */
function Turn({ logic, photo }: { readonly logic: Logic; readonly photo: PagePhoto }): JSX.Element | null {
  const text = messages.value;
  return photo.turn === null ? null : (
    <div class="page-actions">
      <Button
        press={() => {
          logic.scanning.selecting.start(photo.id);
        }}
      >
        {text.turnItAction}
      </Button>
      <Button
        press={() => {
          logic.scanning.accept(photo.id);
        }}
      >
        {text.acceptPhotoAction}
      </Button>
    </div>
  );
}

/** The way to the selection of a part, once the photo has a picture. */
function SelectPart({ logic, photo }: { readonly logic: Logic; readonly photo: PagePhoto }): JSX.Element | null {
  return photo.image === null ? null : (
    <Button
      press={() => {
        logic.scanning.selecting.start(photo.id);
      }}
    >
      {messages.value.selectPartAction}
    </Button>
  );
}

/** What was read of a photo, and what the reader can do with it. */
function Details({
  logic,
  photo,
  url,
  ask,
  button,
}: {
  readonly logic: Logic;
  readonly photo: PagePhoto;
  readonly url: string;
  readonly ask: () => void;
  readonly button: RefObject<HTMLButtonElement | null>;
}): JSX.Element {
  const text = messages.value;
  return (
    <>
      <Picture url={url} />
      {photo.pagesLine === null ? null : <p>{fill(text[photo.pagesLine], { numbers: photo.numbers })}</p>}
      <p class={photo.failed ? "alert" : undefined}>{fill(text[photo.message], { words: photo.words })}</p>
      <Notes photo={photo} />
      <Retake logic={logic} photo={photo} ask={ask} />
      <Turn logic={logic} photo={photo} />
      <div class="page-actions compact">
        <SelectPart logic={logic} photo={photo} />
        <Button
          press={() => {
            logic.scanning.remove(photo.id);
          }}
        >
          {text.removePhoto}
        </Button>
        {photo.retry ? (
          <Button
            press={() => {
              logic.scanning.retry(photo.id);
            }}
          >
            {text.sendPhotoAgain}
          </Button>
        ) : null}
        <button ref={button} type="button" class="quiet" onClick={logic.scanning.close}>
          {text.closePhoto}
        </button>
      </div>
    </>
  );
}

/** The selection of a part of this photo, or null while its details show. */
function selectionOf(logic: Logic, photo: PagePhoto): Selected | null {
  const selected = logic.scanning.selecting.selected.value;
  return selected?.thumbnailId === photo.thumbnailId ? selected : null;
}

/** What the panel shows, is called and does on Escape, with or without a selection. */
function panelOf(
  logic: Logic,
  photo: PagePhoto,
  selection: Selected | null,
): { readonly image: Blob | null; readonly name: string; readonly close: () => void } {
  const text = messages.value;
  if (selection === null) {
    return { image: photo.image, name: fill(text.photoViewLabel, { number: photo.nth }), close: logic.scanning.close };
  }
  return { image: selection.picture, name: text.selectPartLabel, close: logic.scanning.selecting.cancel };
}

/**
 * One photo across the screen with what was read of it. The selection of a part takes the place of the details in
 * the same panel, so one Escape closes it and the focus returns to the thumbnail.
 */
export function PageDetails({
  logic,
  photo,
  ask,
}: {
  readonly logic: Logic;
  readonly photo: PagePhoto;
  readonly ask: () => void;
}): JSX.Element {
  const selection = selectionOf(logic, photo);
  const { image, name, close } = panelOf(logic, photo, selection);
  const url = usePicture(image);
  const button = useRef<HTMLButtonElement | null>(null);
  return (
    <PanelDialog name={name} close={close} first={button}>
      {selection === null ? (
        <Details logic={logic} photo={photo} url={url} ask={ask} button={button} />
      ) : (
        <RegionPanel url={url} region={selection.region} selecting={logic.scanning.selecting} />
      )}
    </PanelDialog>
  );
}

/** A place where pages are missing, with the way to say that it is fine. */
export function GapDetails({
  logic,
  gap,
  ask,
}: {
  readonly logic: Logic;
  readonly gap: Gap;
  readonly ask: () => void;
}): JSX.Element {
  const text = messages.value;
  const button = useRef<HTMLButtonElement | null>(null);
  const close = logic.scanning.close;
  return (
    <PanelDialog name={text.missingViewLabel} close={close} first={button}>
      {/* The sentence says the same, so the drawing is for the eye. */}
      <div class="gap-page" aria-hidden="true">
        <span>{text.missingMark}</span>
        {gap.label === "" ? null : <span>{gap.label}</span>}
      </div>
      <p>{sayOf(gap.note)}</p>
      <div class="page-actions">
        <Button
          press={() => {
            logic.scanning.takeMissing(gap.id);
            ask();
          }}
        >
          {text.missingAddAction}
        </Button>
        <Button
          press={() => {
            logic.reading.acceptMissing([gap.place]);
            close();
          }}
        >
          {text.acceptPhotoAction}
        </Button>
      </div>
      <div class="page-actions">
        <button ref={button} type="button" class="quiet" onClick={close}>
          {text.closePhoto}
        </button>
      </div>
    </PanelDialog>
  );
}
