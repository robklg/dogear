// The check of what is read back from the store of photos of the device.
import { reportFault } from "./faults";
import { isProblemCode, type Photo, type ScannedPage, type StoredOutcome, type StoredPhoto } from "./ports";
import { isRecord, isString } from "./shape";

function pageOf(value: unknown): ScannedPage | null {
  if (!isRecord(value)) {
    return null;
  }
  const { number, words } = value;
  if (typeof words !== "number" || !(number === undefined || typeof number === "number")) {
    return null;
  }
  return number === undefined ? { words } : { number, words };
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

/** What the record says of a retake, which an older record lacks. Null: it cannot be read. */
function retakeOf({
  retakeOf: of,
  isFine,
}: Readonly<Record<string, unknown>>): { readonly retakeOf?: string; readonly isFine?: boolean } | null {
  if (!(of === undefined || isString(of)) || !(isFine === undefined || typeof isFine === "boolean")) {
    return null;
  }
  return { ...(of === undefined ? {} : { retakeOf: of }), ...(isFine === undefined ? {} : { isFine }) };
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
  return kind === "photo" && isString(takenAt) && photo !== null && outcome !== null && retake !== null
    ? { kind, id, sessionId, accountId, takenAt, photo, outcome, ...retake }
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
