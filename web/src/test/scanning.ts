// The photos of a reading session on a core server that answers as a test says.
// A second `madeScanning` on the same device is the page that the browser loads
// after a reload.
import { signal, type Signal } from "@preact/signals";

import type { DeviceReadingSession } from "../logic/device-record";
import type {
  Answer,
  CodeOf,
  PhotoPage,
  PhotoScaler,
  PhotoToRetake,
  RecordedReadingSession,
  RejectionCode,
  ScannedPage,
  ScannedPages,
  UuidSource,
} from "../logic/ports";
import { createScanning, type Scanning } from "../logic/scanning";
import {
  fakeClock,
  fakePhotoScaler,
  fakePhotoStore,
  fakeScheduler,
  fakeUuidSource,
  settled,
  type FakePhotoScaler,
} from "./fakes";

export const SESSION: DeviceReadingSession = {
  kind: "awaitingSummary",
  id: "session-1",
  bookId: "book-1",
  startedAt: "2026-03-14T16:00:00.000Z",
  stoppedAt: "2026-03-14T16:20:00.000Z",
  draft: "",
  scanned: false,
};
/** A reading session that the reader handed in and left with Done. */
export const LEFT: DeviceReadingSession = {
  kind: "submitted",
  id: "session-1",
  bookId: "book-1",
  startedAt: "2026-03-14T16:00:00.000Z",
  stoppedAt: "2026-03-14T16:20:00.000Z",
  summary: "",
  left: true,
};

export const PHOTO = new Blob(["page"], { type: "image/jpeg" });

export type ScanAnswer = Answer<ScannedPages, CodeOf<"scanPages">>;
type RemovalAnswer = Answer<undefined, CodeOf<"removeScan">>;

export const UNREACHABLE = { kind: "unreachable" } as const;

export function read(...pages: ScannedPage[]): ScanAnswer {
  return { kind: "confirmed", data: { pages } };
}

export const UPRIGHT = read({ number: 12, words: 200 });
export const SIDEWAYS = read({ number: 12, words: 150, orientation: "left" });

export function refused(code: RejectionCode): ScanAnswer {
  return { kind: "rejected", code } as ScanAnswer;
}

export interface KeptDevice {
  readonly store: ReturnType<typeof fakePhotoStore>;
  readonly newId: UuidSource;
}

export function keptDevice(): KeptDevice {
  return { store: fakePhotoStore(), newId: fakeUuidSource() };
}

/** An answer that the test gives later. */
export function later<Value>(): { readonly answer: Promise<Value>; readonly give: (value: Value) => void } {
  let give: (value: Value) => void = () => undefined;
  const answer = new Promise<Value>((resolve) => {
    give = resolve;
  });
  return { answer, give };
}

export interface Named {
  readonly toRetake: readonly PhotoToRetake[];
  readonly pages?: readonly { readonly scanId: string; readonly pages: readonly PhotoPage[] }[];
}

export interface MadeScanning {
  readonly device: KeptDevice;
  readonly scanning: Scanning;
  readonly session: Signal<DeviceReadingSession>;
  /** The photos that were sent, in order. */
  readonly sent: readonly Sent[];
  /** What the core server answers to the next photos. A photo beyond them shows an upright page. */
  readonly answers: (ScanAnswer | Promise<ScanAnswer>)[];
  /** The photos whose removal was asked. */
  readonly removed: readonly string[];
  readonly removals: (RemovalAnswer | Promise<RemovalAnswer>)[];
  readonly named: { current: Named };
  readonly scaler: FakePhotoScaler;
}

interface Sent {
  readonly id: string;
  readonly takenAt: string;
  readonly retakeOf: string | undefined;
}

export function madeScanning(
  { store, newId }: KeptDevice = keptDevice(),
  options: { readonly turning?: "itself" | "reader"; readonly scaler?: PhotoScaler } = {},
): MadeScanning {
  const session = signal<DeviceReadingSession>(SESSION);
  const sent: Sent[] = [];
  const answers: (ScanAnswer | Promise<ScanAnswer>)[] = [];
  const removed: string[] = [];
  const removals: (RemovalAnswer | Promise<RemovalAnswer>)[] = [];
  const named: { current: Named } = { current: { toRetake: [] } };
  const scaler = fakePhotoScaler();
  const scanning = createScanning({
    scheduler: fakeScheduler(),
    api: {
      getReadingSession: async (): Promise<Answer<RecordedReadingSession>> =>
        Promise.resolve({
          kind: "confirmed",
          data: {
            state: "awaiting_summary",
            wordsRead: 200,
            pagesRead: 1,
            photosToRetake: named.current.toRetake,
            ...(named.current.pages === undefined ? {} : { photoPages: named.current.pages }),
          },
        }),
      scanPages: async (_session, id, _photo, takenAt, retakeOf) => {
        sent.push({ id, takenAt, retakeOf });
        return answers.shift() ?? UPRIGHT;
      },
      removeScan: async (_session, id) => {
        removed.push(id);
        return removals.shift() ?? { kind: "confirmed", data: undefined };
      },
    },
    photos: options.scaler ?? scaler,
    store,
    session,
    aside: signal(new Set<string>()),
    unstopped: signal<ReadonlySet<string>>(new Set()),
    flush: async () => Promise.resolve(),
    sendAgain: () => false,
    newId,
    clock: fakeClock(),
    account: signal<string | null>("account-1"),
    sender: signal<string | null>("account-1"),
    onNotSignedIn: () => undefined,
    ...(options.turning === undefined ? {} : { turning: options.turning }),
  });
  return { device: { store, newId }, scanning, session, sent, answers, removed, removals, named, scaler };
}

/** The identifier of the photo at this place. */
export function idAt({ scanning }: MadeScanning, place = 0): string {
  return scanning.photos.value[place]?.id ?? "";
}

/** A page with one photo, answered with the given answer. */
export async function withPhoto(
  answer: ScanAnswer = UPRIGHT,
  options: Parameters<typeof madeScanning>[1] = {},
): Promise<MadeScanning> {
  const page = madeScanning(keptDevice(), options);
  await settled();
  page.answers.push(answer);
  page.scanning.add(PHOTO);
  await settled();
  return page;
}

export const HALF = { left: 0, top: 0, width: 0.5, height: 1 };

/** The reader selects the left half of the photo at this place and uses it. */
export async function useLeftHalf(page: MadeScanning, place = 0): Promise<void> {
  page.scanning.selecting.start(idAt(page, place));
  page.scanning.selecting.moveCorner("bottomRight", 0.5, 1);
  page.scanning.selecting.use();
  await settled();
}
