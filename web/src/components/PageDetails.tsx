import type { JSX } from "preact";
import { useEffect, useLayoutEffect, useRef } from "preact/hooks";

import type { Logic, PagePhoto } from "../logic";
import { fill, messages } from "../messages";
import { Button } from "./ui/Button";
import { focusScreenHeading } from "./ui/ScreenFrame";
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

/**
 * One photo across the screen with what was read of it, in a native dialog as
 * a cover is shown. The focus returns to the thumbnail when it goes, and to
 * the heading of the screen when the photo went with it.
 */
export function PageDetails({ logic, photo }: { readonly logic: Logic; readonly photo: PagePhoto }): JSX.Element {
  const text = messages.value;
  const url = usePicture(photo.image);
  const dialog = useRef<HTMLDialogElement | null>(null);
  const button = useRef<HTMLButtonElement | null>(null);
  const close = logic.scanning.close;
  useLayoutEffect(() => {
    const element = dialog.current;
    const opener = document.activeElement;
    element?.showModal();
    button.current?.focus();
    return () => {
      // While the dialog is modal, the page behind it takes no focus.
      element?.close();
      // After the change of the page, so that a thumbnail that went with the photo has left it.
      queueMicrotask(() => {
        if (opener instanceof HTMLElement && opener.isConnected) {
          opener.focus();
        } else {
          focusScreenHeading();
        }
      });
    };
  }, []);
  useEffect(() => {
    const listen = (event: KeyboardEvent): void => {
      if (event.key === "Escape") {
        // The dialog would close itself; the app closes it so that the focus returns.
        event.preventDefault();
        close();
      }
    };
    document.addEventListener("keydown", listen);
    return () => {
      document.removeEventListener("keydown", listen);
    };
  }, [close]);
  return (
    <dialog
      ref={dialog}
      class="cover-view page-view"
      aria-modal="true"
      aria-label={fill(text.photoViewLabel, { number: photo.nth })}
      // The back button of a phone closes a dialog with no key press.
      onClose={close}
    >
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
    </dialog>
  );
}
