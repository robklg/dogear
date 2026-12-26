// What the spine of each book shows. The colour of a cover is read from a small
// copy of its picture, one cover after another, until it has loaded once.
import { effect, signal, type ReadonlySignal } from "@preact/signals";

import type { Books } from "./books";
import type { Book, CoverPixels } from "./ports";
import { colourOfTitle, lookOf, mainColour, thicknessOf, type Colour, type Look } from "./spine";

export interface SpineShown {
  /** From 0 for the thinnest to 1 for the thickest. */
  readonly thickness: number;
  /** A CSS colour, or null while the picture of the cover is awaited. */
  readonly background: string | null;
  readonly ink: Look["ink"];
}

export interface Spines {
  /** Read in a component, so that it renders again once the colour of the cover is known. */
  readonly of: (book: Book) => SpineShown;
  /** Ask again for the pictures that did not load: when the network returns. */
  readonly wake: () => void;
}

export interface SpinesPorts {
  readonly pixels: CoverPixels;
  readonly books: {
    readonly list: ReadonlySignal<readonly Book[]>;
    readonly coverOf: Books["coverOf"];
  };
}

export function createSpines({ pixels, books }: SpinesPorts): Spines {
  // The main colour of each cover, or null where its picture gives none.
  const colours = signal<ReadonlyMap<string, Colour | null>>(new Map());
  const asked = new Set<string>();
  const failed = new Set<string>();
  let queue = Promise.resolve();

  async function read(bookId: string, url: string): Promise<void> {
    const found = await pixels.of(url);
    if (found === null) {
      failed.add(bookId);
    }
    colours.value = new Map(colours.peek()).set(bookId, found === null ? null : mainColour(found));
  }

  function ask(): void {
    for (const { id, hasCover } of books.list.value) {
      const url = hasCover && !asked.has(id) ? books.coverOf(id) : null;
      if (url !== null) {
        asked.add(id);
        queue = queue.then(async () => read(id, url));
      }
    }
  }

  effect(ask);

  return {
    // A spine keeps the colour of its title until the picture loads.
    wake: () => {
      for (const id of failed) {
        asked.delete(id);
      }
      failed.clear();
      ask();
    },
    of: ({ id, title, pageCount, hasCover }) => {
      const thickness = thicknessOf(pageCount);
      if (hasCover && !colours.value.has(id)) {
        return { thickness, background: null, ink: "dark" };
      }
      return { thickness, ...lookOf(colours.value.get(id) ?? colourOfTitle(title)) };
    },
  };
}
