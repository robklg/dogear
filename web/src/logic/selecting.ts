// What a reader selects of a photo: a region of it, turned by quarters.
import { computed, effect, signal, type ReadonlySignal } from "@preact/signals";

import { addedQuarters, isSamePart, movedCorner, nudgedPoint, turnedRegion, WHOLE, type Corner } from "./photo-part";
import type { Photo, PhotoPart, PhotoScaler, Quarters, Region } from "./ports";
import { imageOf } from "./taken";

export interface Selected {
  /** The thumbnail of the photo that the part is of. */
  readonly thumbnailId: string;
  /** The whole photo, turned, or null while it is turned. */
  readonly picture: Blob | null;
  readonly region: Region;
}

export interface Selecting {
  readonly selected: ReadonlySignal<Selected | null>;
  /** Select a part of this photo, starting with the part that it shows. */
  readonly start: (id: string) => void;
  /** Move a corner of the region to a point, as shares of the photo. */
  readonly moveCorner: (corner: Corner, x: number, y: number) => void;
  /** Move a corner by an arrow key. False: the key moves none. */
  readonly nudge: (corner: Corner, key: string) => boolean;
  /** Turn the photo by a quarter, clockwise. */
  readonly turn: () => void;
  /** Send the part in place of the photo, where it differs from what the photo shows. */
  readonly use: () => void;
  readonly cancel: () => void;
}

/** The photo that a selection starts from. */
export interface Source {
  readonly thumbnailId: string;
  readonly whole: Photo;
  /** What the photo shows of the whole one. */
  readonly part: PhotoPart;
  /** The quarters that are proposed to the reader, or null. */
  readonly proposed: Quarters | null;
}

export interface SelectingPorts {
  readonly photos: PhotoScaler;
  readonly sourceOf: (id: string) => Source | null;
  /** The thumbnails that show now. */
  readonly thumbnails: ReadonlySignal<ReadonlySet<string>>;
  /** Replace the photo that the thumbnail has now by this part of the whole one. */
  readonly replace: (thumbnailId: string, part: PhotoPart, isTurned: boolean) => void;
  /** Close the opened photo. */
  readonly close: () => void;
}

interface Selection extends PhotoPart {
  readonly thumbnailId: string;
  readonly whole: Blob;
  /** What the photo showed when the selection started. */
  readonly started: PhotoPart;
  readonly picture: Blob | null;
}

export function createSelecting(ports: SelectingPorts): Selecting & {
  /** Give the selection up, without closing anything. */
  readonly end: () => void;
} {
  const selection = signal<Selection | null>(null);
  // Counts the turns, so that the picture of an earlier one does not show.
  let turns = 0;

  function end(): void {
    turns += 1;
    selection.value = null;
  }

  function change(changed: Partial<Selection>): void {
    const current = selection.peek();
    if (current !== null) {
      selection.value = { ...current, ...changed };
    }
  }

  async function paint(): Promise<void> {
    const current = selection.peek();
    if (current === null) {
      return;
    }
    turns += 1;
    const mine = turns;
    const { whole, quarters } = current;
    if (quarters === 0) {
      change({ picture: whole });
      return;
    }
    change({ picture: null });
    const turned = await ports.photos.scale(whole, { quarters, region: WHOLE });
    if (mine === turns && turned !== null) {
      change({ picture: imageOf(turned) });
    }
  }

  function moveCorner(corner: Corner, x: number, y: number): void {
    const current = selection.peek();
    if (current !== null) {
      change({ region: movedCorner(current.region, corner, x, y) });
    }
  }

  effect(() => {
    const thumbnails = ports.thumbnails.value;
    const current = selection.peek();
    if (current !== null && !thumbnails.has(current.thumbnailId)) {
      end();
    }
  });

  return {
    end,
    selected: computed(() => {
      const current = selection.value;
      return current === null
        ? null
        : { thumbnailId: current.thumbnailId, picture: current.picture, region: current.region };
    }),
    start: (id) => {
      const source = ports.sourceOf(id);
      if (source === null) {
        return;
      }
      const { thumbnailId, whole, part, proposed } = source;
      const by = proposed ?? 0;
      selection.value = {
        thumbnailId,
        whole: imageOf(whole),
        started: part,
        quarters: addedQuarters(part.quarters, by),
        region: turnedRegion(part.region, by),
        picture: null,
      };
      void paint();
    },
    moveCorner,
    nudge: (corner, key) => {
      const current = selection.peek();
      const point = current === null ? null : nudgedPoint(current.region, corner, key);
      if (point !== null) {
        moveCorner(corner, ...point);
      }
      return point !== null;
    },
    turn: () => {
      const current = selection.peek();
      if (current !== null) {
        change({ quarters: addedQuarters(current.quarters, 1), region: turnedRegion(current.region, 1) });
        void paint();
      }
    },
    use: () => {
      const current = selection.peek();
      if (current === null) {
        return;
      }
      const { thumbnailId, quarters, region, started } = current;
      end();
      ports.close();
      if (!isSamePart({ quarters, region }, started)) {
        ports.replace(thumbnailId, { quarters, region }, quarters !== started.quarters);
      }
    },
    cancel: () => {
      end();
      ports.close();
    },
  };
}
