// The photos that can still get a mark from a photo that is not known yet: the
// one of which a retake is on its way, and the ones at the ends of what was read.
// The core server marks a page that is read in part only where it is neither the
// first nor the last page with text, so another page can turn an end into one.
// This is `ordered` and `flaws` of `server/derived/src/dogear_derived/reading.py`,
// as far as the device can follow them.

export interface OrderedPage {
  /** The number that the core server tells, else the one of the photo, else null. */
  readonly number: number | null;
  readonly words: number;
  /** Whether the passage takes the page from this photo, also while nothing is told of it. */
  readonly isGiven: boolean;
}

export interface OrderedPhoto {
  readonly id: string;
  readonly retakeOf: string | null;
  readonly isRegion: boolean;
  /** Whether a page of it may count: the core server does not say that none does. */
  readonly isUsed: boolean;
  /** Whether it has its answer and its marks are known. */
  readonly isKnown: boolean;
  readonly pages: readonly OrderedPage[];
}

interface Placed {
  readonly photo: OrderedPhoto;
  readonly page: OrderedPage;
}

function isNumbered({ page }: Placed): boolean {
  return page.number !== null;
}

/**
 * The number that a page is placed by. One without a number goes with the numbered page beside it on its photo, else
 * with the last numbered one before it, else with the first.
 */
function placeOf(entry: Placed, index: number, all: readonly Placed[]): number {
  const anchor = isNumbered(entry)
    ? entry
    : (all.find((other) => other.photo === entry.photo && isNumbered(other)) ??
      all.slice(0, index).filter(isNumbered).at(-1) ??
      all.find(isNumbered));
  return anchor?.page.number ?? 0;
}

/** The photos of the first and of the last page with text that counts. A region is cut off nowhere, so it is none. */
function atTheEnds(photos: readonly OrderedPhoto[]): readonly string[] {
  const all = photos
    .filter((photo) => photo.isKnown)
    .flatMap((photo) => photo.pages.map((page): Placed => ({ photo, page })));
  const withText = all
    .map((entry, index) => ({ ...entry, place: placeOf(entry, index, all) }))
    .filter(({ photo, page }) => photo.isUsed && page.isGiven && page.words > 0)
    .sort((one, other) => one.place - other.place);
  return [...withText.slice(0, 1), ...withText.slice(-1)].flatMap(({ photo }) => (photo.isRegion ? [] : [photo.id]));
}

/** The photos that can still get a mark. The input is in the order in which the photos were taken. */
export function canStillBeMarked(photos: readonly OrderedPhoto[]): ReadonlySet<string> {
  const unknown = photos.filter((photo) => !photo.isKnown);
  if (unknown.length === 0) {
    return new Set();
  }
  return new Set([...unknown.flatMap(({ retakeOf }) => retakeOf ?? []), ...atTheEnds(photos)]);
}
