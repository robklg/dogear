import type { JSX } from "preact";
import { useRef } from "preact/hooks";

import type { Gap, Logic, PagePhoto } from "../logic";
import { fill, messages } from "../messages";
import { PanelDialog } from "./PanelDialog";
import { Button } from "./ui/Button";
import { usePicture } from "./usePicture";

/** Why the photo is better taken again, and what the reader can do about it. */
function Retake({ logic, photo }: { readonly logic: Logic; readonly photo: PagePhoto }): JSX.Element | null {
  const text = messages.value;
  return photo.mark === null ? null : (
    <>
      <p>{text[photo.mark]}</p>
      <div class="page-actions">
        <Button
          press={() => {
            logic.scanning.retake(photo.id);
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
    </>
  );
}

/** One photo across the screen with what was read of it. */
export function PageDetails({ logic, photo }: { readonly logic: Logic; readonly photo: PagePhoto }): JSX.Element {
  const text = messages.value;
  const url = usePicture(photo.image);
  const button = useRef<HTMLButtonElement | null>(null);
  const close = logic.scanning.close;
  return (
    <PanelDialog name={fill(text.photoViewLabel, { number: photo.nth })} close={close} first={button}>
      <img src={url} alt="" />
      {photo.pagesLine === null ? null : <p>{fill(text[photo.pagesLine], { numbers: photo.numbers })}</p>}
      <p class={photo.failed ? "alert" : undefined}>{fill(text[photo.message], { words: photo.words })}</p>
      <Retake logic={logic} photo={photo} />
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
export function GapDetails({ logic, gap }: { readonly logic: Logic; readonly gap: Gap }): JSX.Element {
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
      <p>{fill(text[gap.note.message], gap.note.values)}</p>
      <div class="page-actions">
        <Button
          press={() => {
            logic.scanning.takeMissing(gap.id);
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
