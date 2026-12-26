import type { JSX } from "preact";

/**
 * The ribbon of a book with an unfinished reading session. It stands inside its
 * cover or spine, so it moves with the book.
 */
export function Ribbon({ shown }: { readonly shown: boolean | undefined }): JSX.Element | null {
  return shown === true ? <span class="unfinished-mark" /> : null;
}
