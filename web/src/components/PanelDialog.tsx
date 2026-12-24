import type { ComponentChildren, JSX, RefObject } from "preact";
import { useEffect, useLayoutEffect, useRef } from "preact/hooks";

import { focusScreenHeading } from "./ui/ScreenFrame";

/**
 * A panel across the screen about one thing of the row of photos, in a native dialog as a cover
 * is shown. `first` takes the focus, which returns to the opener when the panel goes, and to the
 * heading of the screen when the opener went with it.
 */
export function PanelDialog({
  name,
  close,
  first,
  children,
}: {
  readonly name: string;
  readonly close: () => void;
  readonly first: RefObject<HTMLButtonElement | null>;
  readonly children: ComponentChildren;
}): JSX.Element {
  const dialog = useRef<HTMLDialogElement | null>(null);
  useLayoutEffect(() => {
    const element = dialog.current;
    const opener = document.activeElement;
    element?.showModal();
    first.current?.focus();
    return () => {
      // While the dialog is modal, the page behind it takes no focus.
      element?.close();
      // After the change of the page, so that an opener that went has left it.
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
      aria-label={name}
      // The back button of a phone closes a dialog with no key press.
      onClose={close}
    >
      {children}
    </dialog>
  );
}
