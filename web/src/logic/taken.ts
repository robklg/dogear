// A photo of pages as the device holds it, and how one photo takes the place of
// another: a region that the reader selected, or a turn.
import { orientationOf, quartersToUpright } from "./orientation";
import { addedQuarters, turnedRegion, WHOLE } from "./photo-part";
import type {
  Orientation,
  Photo,
  PhotoPart,
  RecordedPhoto,
  RejectionCode,
  StoredOutcome,
  StoredPhoto,
  Turned,
} from "./ports";
import { recoveryOf } from "./recovery";

export type Outcome = StoredOutcome | { readonly kind: "sending" };

export interface Taken extends RecordedPhoto {
  /** When it was taken: of the photos of one page, the core server keeps the last. */
  readonly takenAt: string;
  readonly image: Blob;
  // `image` is the original until it is scaled.
  /** The photo as it is sent and stored. Null until it is scaled, and when it cannot be. */
  readonly scaled: Photo | null;
  readonly outcome: Outcome;
  /** The photo that it was taken in place of, or null. */
  readonly retakeOf: string | null;
  /** Whether the reader said that it needs no retake. */
  readonly isFine: boolean;
  /** Whether it is not to be asked for again while reading (DEVICE-026). */
  readonly isAsked: boolean;
  /** The photo that it was made from and how, or null for a photo as it was taken. */
  readonly part: (PhotoPart & { readonly whole: Photo }) | null;
  /**
   * The photo that the core server is told to remove once this one is read and kept, or null. It was read, except while
   * this one waits for its cut or its cut failed: the photo beside it can still wait for its answer then.
   */
  readonly replaces: string | null;
  /** The photo that was not read and that goes once this one is stored, or null. It is not stored. */
  readonly supersedes: string | null;
  readonly turning: Turned | null;
  /** The identifier of its thumbnail: a photo that replaces another one takes it over. It is not stored. */
  readonly thumbnailId: string;
}

export const SENDING: Outcome = { kind: "sending" };
export const NOT_SENT: StoredOutcome = { kind: "notSent" };

/** Whether another attempt with the same photo can succeed. */
export function canDeliver(outcome: Outcome): boolean {
  return (
    outcome.kind === "notSent" ||
    (outcome.kind === "refused" && recoveryOf("scanPages", outcome.code) === "wait")
  );
}

/** Whether the core server has said what became of the photo, for good. */
export function isAnswered(outcome: Outcome): boolean {
  return outcome.kind !== "sending" && !canDeliver(outcome);
}

export function isRefusedForGood(outcome: Outcome): boolean {
  return outcome.kind === "refused" && !canDeliver(outcome);
}

// The refusals that come after the core server may have kept the photo (PRIV-006). Each other one comes before, or
// belongs to a reading session that is gone.
const HELD_ALTHOUGH_REFUSED: ReadonlySet<string> = new Set<RejectionCode>([
  "page_not_recognised",
  "scans_too_many",
  "page_reading_unavailable",
]);

/** Whether the core server may hold something of a photo with this outcome, so it is told of its removal. */
export function mayBeHeld(outcome: Outcome): boolean {
  return outcome.kind !== "refused" || HELD_ALTHOUGH_REFUSED.has(outcome.code);
}

export function imageOf({ bytes, mediaType }: Photo): Blob {
  // A copy, because a Blob takes no view of a shared buffer.
  return new Blob([new Uint8Array(bytes)], { type: mediaType });
}

interface Replacing {
  readonly replaces?: string | null | undefined;
  readonly supersedes?: string | null | undefined;
  readonly outcome: Outcome;
}

/** The photos that a photo takes the place of. One that is refused for good, or could not be cut, replaces nothing. */
function takenPlaceOf({ replaces, supersedes, outcome }: Replacing): readonly string[] {
  return isRefusedForGood(outcome) ? [] : [replaces, supersedes].filter((id) => id !== null && id !== undefined);
}

/** The identifiers of the photos that do not show, because another one takes their place. */
export function hiddenBy(photos: readonly Replacing[]): ReadonlySet<string> {
  return new Set(photos.flatMap(takenPlaceOf));
}

/**
 * The hidden photos that the device keeps, also of a reading session that the reader has left: the one that takes
 * their place is not stored yet, or the app has to turn them when that one is refused.
 */
export function neededBy(photos: readonly Taken[]): ReadonlySet<string> {
  const hidden = hiddenBy(photos);
  const toTurn = photos.filter((photo) => hidden.has(photo.id) && orientationToTurn(photo) !== null);
  return new Set([...hiddenBy(photos.filter((photo) => photo.scaled === null)), ...toTurn.map(({ id }) => id)]);
}

/** The photo itself and each one that it hides, at any remove. */
function withAllHidden(photos: readonly Taken[], photo: Taken): readonly Taken[] {
  const ids = takenPlaceOf(photo);
  return [photo, ...photos.filter((other) => ids.includes(other.id)).flatMap((other) => withAllHidden(photos, other))];
}

/**
 * What goes when a reader removes the photo that shows: with it each one that it hides. One that a further photo is to
 * replace stays, because that photo can still be refused (SCAN-053).
 */
export function goneWith(photos: readonly Taken[], photo: Taken): readonly Taken[] {
  const gone = new Set(withAllHidden(photos, photo));
  const stays = new Set(photos.filter((other) => !gone.has(other)).flatMap((other) => withAllHidden(photos, other)));
  return [...gone].filter((each) => !stays.has(each));
}

/** A photo that was made from another one, in its place: a region of it, or a turn. */
export function replacementOf(
  base: Taken,
  id: string,
  { quarters, region }: PhotoPart,
  turning: Turned | null,
): Taken | null {
  const whole = base.part?.whole ?? base.scaled;
  if (whole === null) {
    return null;
  }
  const isRead = base.outcome.kind === "read";
  return {
    id,
    sessionId: base.sessionId,
    accountId: base.accountId,
    takenAt: base.takenAt,
    image: imageOf(whole),
    scaled: null,
    outcome: SENDING,
    retakeOf: base.retakeOf,
    isFine: false,
    isAsked: base.isAsked,
    part: { whole, quarters, region },
    replaces: isRead ? base.id : base.replaces,
    supersedes: isRead ? null : base.id,
    turning,
    thumbnailId: base.thumbnailId,
  };
}

/** The photos with the new one right after the one that it is made from. */
export function insertedAfter(photos: readonly Taken[], after: string, made: Taken): readonly Taken[] {
  return photos.flatMap((photo) => (photo.id === after ? [photo, made] : [photo]));
}

/**
 * What a new state of a photo that was not read means for the ones that are to take its place: they replace what it
 * was to replace.
 */
export function handedOn(photos: readonly Taken[], { id, replaces }: Taken): readonly Taken[] {
  return photos.map((other) => (other.supersedes === id ? { ...other, replaces } : other));
}

/** What a photo that goes or is refused means for the ones that are to replace it: they replace what it was to replace. */
export function passedOn(photos: readonly Taken[], { id, replaces }: Taken): readonly Taken[] {
  return photos.map((other) => (other.replaces === id ? { ...other, replaces } : other));
}

/**
 * The place that a photo takes once it is ready to be sent: the photo that was read and that it is to replace, and the
 * ones that were not read. Those go now, because they give nothing that can be lost.
 */
export function placeOf(
  { supersedes, replaces }: Taken,
  photos: readonly Taken[],
): { readonly replaces: string | null; readonly gone: readonly Taken[] } {
  const find = (id: string | null): Taken | undefined => photos.find((photo) => photo.id === id);
  const superseded = find(supersedes);
  if (superseded?.outcome.kind === "read") {
    // Read while this one was made.
    return { replaces: superseded.id, gone: [] };
  }
  const base = find(replaces);
  const isRead = base === undefined || base.outcome.kind === "read";
  const gone = [superseded, isRead ? undefined : base].filter((photo) => photo !== undefined);
  return { replaces: isRead ? replaces : base.replaces, gone };
}

interface Turnable extends Replacing {
  readonly id: string;
  readonly turning?: Turned | null | undefined;
  readonly isFine?: boolean | undefined;
}

/** The orientation from which a turn repairs a photo that was read and that nobody turned or accepted, or null. */
function orientationToTurn({ turning, isFine, outcome }: Turnable): Orientation | null {
  const isTurned = turning !== undefined && turning !== null;
  return isTurned || isFine === true || outcome.kind !== "read" ? null : orientationOf(outcome.pages);
}

/**
 * The orientation from which the app has to turn a photo now, or null: while another photo takes its place, there is
 * nothing to turn. The one rule for the page and for what a reload finds in the store (SCAN-055).
 */
export function turnDue(photo: Turnable, photos: readonly Turnable[]): Orientation | null {
  const orientation = orientationToTurn(photo);
  return orientation === null || hiddenBy(photos).has(photo.id) ? null : orientation;
}

/** The photo that the app makes to turn this one upright, or null where no turn is due. */
export function turnedPhoto(photo: Taken, photos: readonly Taken[], newId: () => string): Taken | null {
  const orientation = turnDue(photo, photos);
  if (orientation === null) {
    return null;
  }
  const by = quartersToUpright(orientation);
  const quarters = addedQuarters(photo.part?.quarters ?? 0, by);
  return replacementOf(photo, newId(), { quarters, region: turnedRegion(photo.part?.region ?? WHOLE, by) }, "app");
}

/** The order of the photos: by the moment they were taken, a replaced one before its replacement. */
export function byMoment(one: Taken, other: Taken): number {
  // The moments are ISO 8601 in UTC, so they sort as text.
  const moment = one.takenAt.localeCompare(other.takenAt);
  if (moment !== 0) {
    return moment;
  }
  return Number(one.replaces === other.id) - Number(other.replaces === one.id);
}

/**
 * Each photo in the thumbnail of the one that it replaces, as after the use of a part or a turn. Of two that are to
 * replace the same photo, the second keeps its own.
 */
export function inThumbnails(photos: readonly Taken[]): readonly Taken[] {
  const placed = new Map<string, Taken>();
  const handedOver = new Set<string>();
  for (const photo of photos) {
    const [replaced] = takenPlaceOf(photo);
    const before = replaced === undefined || handedOver.has(replaced) ? undefined : placed.get(replaced);
    placed.set(photo.id, { ...photo, thumbnailId: before?.thumbnailId ?? photo.thumbnailId });
    if (before !== undefined) {
      handedOver.add(before.id);
    }
  }
  return [...placed.values()];
}

/** The record of a photo in the store, or null while there is nothing to store. */
export function recordOf(photo: Taken): StoredPhoto | null {
  const { id, sessionId, accountId, takenAt, scaled, outcome, retakeOf, isFine, isAsked, part, replaces, turning } =
    photo;
  if (scaled === null) {
    return null;
  }
  return {
    kind: "photo",
    id,
    sessionId,
    accountId,
    takenAt,
    photo: scaled,
    outcome: outcome.kind === "sending" ? NOT_SENT : outcome,
    ...(retakeOf === null ? {} : { retakeOf }),
    ...(isFine ? { isFine } : {}),
    ...(isAsked ? { asked: isAsked } : {}),
    ...(part === null ? {} : { part }),
    ...(replaces === null ? {} : { replaces }),
    ...(turning === null ? {} : { turning }),
  };
}
