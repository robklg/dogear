// The check of what is read back from the store of photos of the device.
import { reportFault } from "./faults";
import {
  isProblemCode,
  type Orientation,
  type Photo,
  type PhotoPart,
  type Quarters,
  type Region,
  type ScannedPage,
  type StoredOutcome,
  type StoredPhoto,
  type Turned,
} from "./ports";
import { isRecord, isString } from "./shape";

function isNumber(value: unknown): value is number {
  return typeof value === "number";
}

function isOrientation(value: unknown): value is Orientation {
  return value === "right" || value === "bottom" || value === "left";
}

function isTurned(value: unknown): value is Turned {
  return value === "reader" || value === "app" || value === "tried";
}

function isQuarters(value: unknown): value is Quarters {
  return value === 0 || value === 1 || value === 2 || value === 3;
}

/** Whether the value is missing or passes the check. */
function isMissingOr<Value>(value: unknown, check: (of: unknown) => of is Value): value is Value | undefined {
  return value === undefined || check(value);
}

function pageOf(value: unknown): ScannedPage | null {
  if (!isRecord(value)) {
    return null;
  }
  const { number, words, orientation } = value;
  if (typeof words !== "number" || !isMissingOr(number, isNumber) || !isMissingOr(orientation, isOrientation)) {
    return null;
  }
  return {
    ...(number === undefined ? {} : { number }),
    words,
    ...(orientation === undefined ? {} : { orientation }),
  };
}

function outcomeOf(value: unknown): StoredOutcome | null {
  if (!isRecord(value)) {
    return null;
  }
  switch (value["kind"]) {
    case "notSent":
      return { kind: "notSent" };
    case "refused": {
      const code = value["code"];
      return isProblemCode(code) && code !== "not_signed_in" ? { kind: "refused", code } : null;
    }
    case "read": {
      const stored: unknown = value["pages"];
      if (!Array.isArray(stored)) {
        return null;
      }
      const pages = stored.map(pageOf).filter((page) => page !== null);
      return pages.length === stored.length ? { kind: "read", pages } : null;
    }
    default:
      return null;
  }
}

function photoOf(value: unknown): Photo | null {
  if (!isRecord(value)) {
    return null;
  }
  const { bytes, mediaType } = value;
  return bytes instanceof Uint8Array && mediaType === "image/jpeg" ? { bytes, mediaType } : null;
}

function isBoolean(value: unknown): value is boolean {
  return typeof value === "boolean";
}

type Retaken = Pick<Extract<StoredPhoto, { kind: "photo" }>, "retakeOf" | "isFine" | "asked">;

/** What the record says of a retake, which an older record lacks. Null: it cannot be read. */
function retakeOf({
  retakeOf: of,
  isFine,
  asked,
}: Readonly<Record<string, unknown>>): Retaken | null {
  if (!(of === undefined || isString(of)) || !isMissingOr(isFine, isBoolean) || !isMissingOr(asked, isBoolean)) {
    return null;
  }
  return {
    ...(of === undefined ? {} : { retakeOf: of }),
    ...(isFine === undefined ? {} : { isFine }),
    ...(asked === undefined ? {} : { asked }),
  };
}

function regionOf(value: unknown): Region | null {
  if (!isRecord(value)) {
    return null;
  }
  const { left, top, width, height } = value;
  return isNumber(left) && isNumber(top) && isNumber(width) && isNumber(height) ? { left, top, width, height } : null;
}

function partOf(value: unknown): (PhotoPart & { readonly whole: Photo }) | null {
  if (!isRecord(value)) {
    return null;
  }
  const { quarters } = value;
  const whole = photoOf(value["whole"]);
  const region = regionOf(value["region"]);
  return whole !== null && region !== null && isQuarters(quarters) ? { whole, quarters, region } : null;
}

type Made = Pick<Extract<StoredPhoto, { kind: "photo" }>, "part" | "replaces" | "turning">;

/** What the record says of a region or a turn, which an older record lacks. Null: it cannot be read. */
function madeOf({ part, replaces, turning }: Readonly<Record<string, unknown>>): Made | null {
  const made = part === undefined ? undefined : partOf(part);
  if (made === null || !isMissingOr(replaces, isString) || !isMissingOr(turning, isTurned)) {
    return null;
  }
  return {
    ...(made === undefined ? {} : { part: made }),
    ...(replaces === undefined ? {} : { replaces }),
    ...(turning === undefined ? {} : { turning }),
  };
}

function storedPhotoOf(value: unknown): StoredPhoto | null {
  if (!isRecord(value)) {
    return null;
  }
  const { kind, id, sessionId, accountId, takenAt } = value;
  if (!isString(id) || !isString(sessionId) || !isString(accountId)) {
    return null;
  }
  if (kind === "removal") {
    return { kind, id, sessionId, accountId };
  }
  const photo = photoOf(value["photo"]);
  const outcome = outcomeOf(value["outcome"]);
  const retake = retakeOf(value);
  const made = madeOf(value);
  return kind === "photo" && isString(takenAt) && photo !== null && outcome !== null && retake !== null && made !== null
    ? { kind, id, sessionId, accountId, takenAt, photo, outcome, ...retake, ...made }
    : null;
}

/** The records that this code can read. One that it cannot read is told and stays in the store. */
export function parseStoredPhotos(values: readonly unknown[]): readonly StoredPhoto[] {
  const records = values.map(storedPhotoOf).filter((record) => record !== null);
  if (records.length < values.length) {
    reportFault({ kind: "unreadableStoredValue", value: "pagePhoto" });
  }
  return records;
}
