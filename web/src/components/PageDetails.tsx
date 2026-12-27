import type { JSX } from "preact";
import { useRef } from "preact/hooks";

import type { Gap, Logic, PagePhoto, Sentence } from "../logic";
import { fill, messages, sayOf } from "../messages";
import { PanelDialog } from "./PanelDialog";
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

/** What is said of the pages of a photo, one sentence each. */
function Notes({ notes }: { readonly notes: readonly Sentence[] }): JSX.Element {
  return (
    <>
      {notes.map((note) => {
        const said = sayOf(note);
        return <p key={said}>{said}</p>;
      })}
    </>
  );
}

/** One photo across the screen with what was read of it. */
export function PageDetails({
  logic,
  photo,
  ask,
}: {
  readonly logic: Logic;
  readonly photo: PagePhoto;
  readonly ask: () => void;
}): JSX.Element {
  const text = messages.value;
  const url = usePicture(photo.image);
  const button = useRef<HTMLButtonElement | null>(null);
  const close = logic.scanning.close;
  return (
    <PanelDialog name={fill(text.photoViewLabel, { number: photo.nth })} close={close} first={button}>
      <Picture url={url} />
      {photo.pagesLine === null ? null : <p>{fill(text[photo.pagesLine], { numbers: photo.numbers })}</p>}
      <p class={photo.failed ? "alert" : undefined}>{fill(text[photo.message], { words: photo.words })}</p>
      <Notes notes={photo.notes} />
      <Retake logic={logic} photo={photo} ask={ask} />
      <div class="page-actions">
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
        <button ref={button} type="button" class="quiet" onClick={close}>
          {text.closePhoto}
        </button>
      </div>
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
