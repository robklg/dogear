// What a reader is told of the pages that no photo shows.
import type { MessageKey } from "../messages";
import type { MissingBetweenPhotos, MissingPages, MissingPlace } from "./ports";

export interface MissingNotice {
  readonly message: MessageKey;
  readonly values: Readonly<Record<string, string>>;
  /** Where the sentence says that pages are missing: what the reader calls fine. */
  readonly places: readonly MissingPlace[];
}

type Sentence = Pick<MissingNotice, "message" | "values">;

/** The sentences that name the missing pages, by how many there are. */
const NAMING: readonly MessageKey[] = ["missingOne", "missingTwo", "missingThree", "missingFour"];
const PLACEHOLDERS = ["first", "second", "third", "fourth"] as const;

export function isBetweenPhotos(place: MissingPlace): place is MissingBetweenPhotos {
  return "afterScanId" in place;
}

export function isBetweenNumbers(place: MissingPlace): place is MissingPages {
  return !isBetweenPhotos(place);
}

/** The numbers of the missing pages of a place, none where they are not certain. */
function numbersOf(place: MissingPlace): readonly number[] {
  if (isBetweenPhotos(place)) {
    return [];
  }
  const { after, before, count } = place;
  return count === before - after - 1 ? Array.from({ length: count }, (_, index) => after + 1 + index) : [];
}

function naming(message: MessageKey, numbers: readonly number[]): Sentence {
  const entries = numbers.map((number, index): [string, string] => [PLACEHOLDERS[index] ?? "", String(number)]);
  return { message, values: Object.fromEntries(entries) };
}

/** The sentence of places of which a page has no certain number. */
function counting(places: readonly MissingPages[], total: number): Sentence {
  const [only] = places;
  return places.length === 1 && total === 1 && only !== undefined
    ? { message: "missingBetween", values: { after: String(only.after), before: String(only.before) } }
    : { message: "missingSome", values: { count: String(total) } };
}

function sentenceOf(places: readonly MissingPlace[]): Sentence {
  const numbered = places.filter(isBetweenNumbers);
  if (numbered.length === places.length) {
    return sentenceOfNumbered(numbered);
  }
  // How many pages are missing between two photos is not known, so the places are counted.
  return places.length === 1
    ? { message: "missingBetweenPhotos", values: {} }
    : { message: "missingPlaces", values: { count: String(places.length) } };
}

function sentenceOfNumbered(places: readonly MissingPages[]): Sentence {
  const numbers = places.flatMap(numbersOf);
  const total = places.reduce((sum, { count }) => sum + count, 0);
  const message = numbers.length === total ? NAMING[total - 1] : undefined;
  return message === undefined ? counting(places, total) : naming(message, numbers);
}

/** Whether a place lies within one that the reader called fine. */
function isWithin(place: MissingPlace, fine: MissingPlace): boolean {
  if (isBetweenPhotos(place)) {
    return (
      isBetweenPhotos(fine) && fine.afterScanId === place.afterScanId && fine.beforeScanId === place.beforeScanId
    );
  }
  return !isBetweenPhotos(fine) && fine.after <= place.after && place.before <= fine.before;
}

/** A place where pages are missing, as the row of photos shows it. */
export interface Gap {
  readonly id: string;
  /** The numbers of the missing pages, such as "13–14", or empty where they are not certain. */
  readonly label: string;
  /** What is said of this place alone. */
  readonly note: Pick<MissingNotice, "message" | "values">;
  readonly place: MissingPlace;
}

/** A photo as far as its place in the row asks. */
export interface PlacedPhoto {
  readonly id: string;
  readonly numbers: readonly number[];
  /** Whether a page of it counts: a photo that is not used shows no place in the book. */
  readonly isUsed: boolean;
}

function gapOf(place: MissingPlace): Gap {
  const [after, before] = isBetweenPhotos(place)
    ? [place.afterScanId, place.beforeScanId]
    : [String(place.after), String(place.before)];
  return {
    id: `gap-${after}-${before}`,
    label: numbersOf(place).join("–"),
    note: sentenceOf([place]),
    place,
  };
}

/** What the camera asks for, when the reader photographs a place where pages are missing. */
export function askingFor(place: MissingPlace): Pick<MissingNotice, "message" | "values"> {
  const numbers = numbersOf(place);
  const message = numbers.length === 0 ? "missingTakeUnnamed" : numbers.length === 1 ? "missingTakeOne" : "missingTakeSome";
  return { message, values: { pages: numbers.join("–") } };
}

/** The position in the row of a gap: after the photo before it, else before the one after it, else at the end. */
function positionOf(place: MissingPlace, photos: readonly PlacedPhoto[]): number {
  if (!isBetweenPhotos(place)) {
    return positionOfNumbered(place, photos);
  }
  const earlier = photos.findIndex(({ id }) => id === place.afterScanId);
  const later = photos.findIndex(({ id }) => id === place.beforeScanId);
  return earlier >= 0 ? earlier + 1 : later >= 0 ? later : photos.length;
}

/** The same by the page numbers that the photos show: the nearest page before the gap, else the one after it. */
function positionOfNumbered({ after, before }: MissingPages, photos: readonly PlacedPhoto[]): number {
  const shown = photos.flatMap(({ numbers, isUsed }, index) =>
    isUsed ? numbers.map((number) => ({ number, index })) : [],
  );
  const earlier = shown.filter(({ number }) => number <= after).sort((one, other) => one.number - other.number);
  const later = shown.filter(({ number }) => number >= before).sort((one, other) => one.number - other.number);
  const last = earlier.at(-1);
  return last === undefined ? (later[0]?.index ?? photos.length) : last.index + 1;
}

/** The identifiers of the photos in their order, with a gap wherever pages are missing. */
export function withGaps(photos: readonly PlacedPhoto[], places: readonly MissingPlace[]): readonly (string | Gap)[] {
  const gaps = places.map((place) => ({ position: positionOf(place, photos), gap: gapOf(place) }));
  const at = (position: number): readonly Gap[] =>
    gaps.filter((each) => each.position === position).map(({ gap }) => gap);
  return [...photos.flatMap(({ id }, index) => [...at(index), id]), ...at(photos.length)];
}

/** What to say of the places that the reader has not called fine, or null. */
export function missingNoticeOf(
  missing: readonly MissingPlace[],
  fine: readonly MissingPlace[],
): MissingNotice | null {
  const places = missing.filter((place) => !fine.some((other) => isWithin(place, other)));
  return places.length === 0 ? null : { ...sentenceOf(places), places };
}
