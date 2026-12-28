// The line of the camera for pages that says where to go on.
import { computed, type ReadonlySignal } from "@preact/signals";

import type { PlainSentence } from "../messages";
import type { Scanning } from "./scanning";

/** The page after the highest one that was read, or null where there is none to tell (SCAN-061). */
export function likelyNext(lastPage: number | null, pageCount: number | null): number | null {
  // A last page beyond the page count is of another printing, and the book goes on.
  return lastPage === null || lastPage === pageCount ? null : lastPage + 1;
}

export interface PageNotePorts {
  readonly scanning: Pick<Scanning, "lastPage" | "counted" | "settled">;
  /** On which page the reading session likely started, or null. */
  readonly startNote: ReadonlySignal<PlainSentence | null>;
  /** The page count of the book of the reading session, or null. */
  readonly pageCount: ReadonlySignal<number | null>;
}

/**
 * The likely next page, else the start page before the first photo (SCAN-044), else nothing. The start page helps
 * once: it does not come back while a photo waits or after the last page of the book.
 */
export function createPageNote({ scanning, startNote, pageCount }: PageNotePorts): ReadonlySignal<PlainSentence | null> {
  return computed(() => {
    const next = likelyNext(scanning.lastPage.value, pageCount.value);
    if (next !== null) {
      return { message: "nextPageNote", values: { page: String(next) } };
    }
    return scanning.settled.value && !scanning.counted.value ? startNote.value : null;
  });
}
