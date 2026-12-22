import type { JSX } from "preact";
import { useEffect, useRef } from "preact/hooks";

import { fill, messages } from "../messages";

interface CoverViewProps {
  /** Where the browser finds the cover. */
  readonly url: string;
  /** The title of the book, which names the dialog. */
  readonly title: string;
  readonly close: () => void;
  /** Whether the dialog is modal: the page behind it is out of reach and the focus stays inside. Only a sample is not. */
  readonly modal?: boolean;
}

/**
 * A cover across the screen, in a native dialog: the browser keeps the focus
 * inside it, puts it above the page and gives it the whole screen. The close
 * button has the focus while it shows; Escape and a tap beside the picture
 * close it too.
 */
export function CoverView({ url, title, close, modal = true }: CoverViewProps): JSX.Element {
  const text = messages.value;
  const dialog = useRef<HTMLDialogElement | null>(null);
  const button = useRef<HTMLButtonElement | null>(null);
  const latest = useRef(close);
  latest.current = close;
  useEffect(() => {
    const element = dialog.current;
    if (element === null) {
      return;
    }
    if (modal) {
      element.showModal();
      button.current?.focus();
    } else {
      element.show();
    }
  }, [modal]);
  useEffect(() => {
    const listen = (event: KeyboardEvent): void => {
      if (event.key === "Escape") {
        // The dialog would close itself; the app closes it so that the focus returns.
        event.preventDefault();
        latest.current();
      }
    };
    document.addEventListener("keydown", listen);
    return () => {
      document.removeEventListener("keydown", listen);
    };
  }, []);
  return (
    <dialog
      ref={dialog}
      class="cover-view"
      aria-modal={modal ? "true" : undefined}
      aria-label={fill(text.coverViewLabel, { title })}
      onClick={(event) => {
        if (event.target === event.currentTarget) {
          close();
        }
      }}
    >
      <img src={url} alt="" />
      <button ref={button} type="button" class="quiet" onClick={close}>
        {text.closeCover}
      </button>
    </dialog>
  );
}
