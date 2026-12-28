import type { JSX } from "preact";

import { fill, messages } from "../messages";

/** That the core server keeps photos of pages, for how many days and why (SCREEN-094). Nothing where it keeps none. */
export function KeptPhotosNote({ days }: { readonly days: number | null }): JSX.Element | null {
  if (days === null) {
    return null;
  }
  const text = days === 1 ? messages.value.photosKeptOne : messages.value.photosKept;
  return <p class="hint">{fill(text, { count: String(days) })}</p>;
}
