// Stand-ins for what main.tsx passes to the logic. Time passes and tasks run
// only when a test says so.
import type {
  Account,
  AccountApi,
  Answer,
  Clock,
  KeyValueStorage,
  ReadingSessionWrites,
  RejectionCode,
  Scheduler,
  UuidSource,
} from "../logic/ports";

export interface FakeStorage extends KeyValueStorage {
  /** Make every later write fail, as a browser does when its storage is full. */
  refuseWrites(): void;
}

export function fakeStorage(): FakeStorage {
  const items = new Map<string, string>();
  let refusing = false;
  return {
    getItem: (key) => items.get(key) ?? null,
    setItem: (key, value) => {
      if (refusing) {
        throw new Error("The storage is full.");
      }
      items.set(key, value);
    },
    removeItem: (key) => {
      items.delete(key);
    },
    refuseWrites: () => {
      refusing = true;
    },
  };
}

export interface FakeClock extends Clock {
  advance(milliseconds: number): void;
}

export const CLOCK_START = "2026-03-14T16:00:00.000Z";

export function fakeClock(): FakeClock {
  let current = Date.parse(CLOCK_START);
  return {
    now: () => current,
    advance: (milliseconds) => {
      current += milliseconds;
    },
  };
}

export interface FakeScheduler extends Scheduler {
  /** The delays of the tasks that wait, in the order in which they were scheduled. */
  delays(): readonly number[];
  /** Run the task that was scheduled first, as if its delay had passed. */
  runNext(): void;
}

export function fakeScheduler(): FakeScheduler {
  let waiting: { readonly task: () => void; readonly delay: number }[] = [];
  return {
    schedule: (task, delay) => {
      const entry = { task, delay };
      waiting.push(entry);
      return () => {
        waiting = waiting.filter((other) => other !== entry);
      };
    },
    delays: () => waiting.map((entry) => entry.delay),
    runNext: () => {
      const [first, ...rest] = waiting;
      waiting = rest;
      first?.task();
    },
  };
}

/** The identifier that a fake source gives at its nth call. */
export function fakeUuid(nth: number): string {
  return `00000000-0000-4000-8000-${String(nth).padStart(12, "0")}`;
}

export function fakeUuidSource(): UuidSource {
  let count = 0;
  return () => {
    count += 1;
    return fakeUuid(count);
  };
}

export const PASSWORD = "correct horse battery staple";

export type WriteKind = "start" | "stop" | "summary";

/** One write that the core server recorded, with the account whose sign-in the request carried. */
export interface ReceivedWrite {
  readonly account: string;
  readonly kind: WriteKind;
  readonly readingSessionId: string;
  readonly content: unknown;
}

export interface FakeCoreServer extends AccountApi, ReadingSessionWrites {
  readonly received: readonly ReceivedWrite[];
  goDown(): void;
  comeUp(): void;
  /** Keep every answer back until `resume`, as a slow network does. */
  pause(): void;
  resume(): void;
  /** End the sign-in that the browser holds, as the core server does after 90 days. */
  endSignIn(): void;
  /** Hold the sign-in of an account, as after a sign-in in another tab or an earlier visit. */
  holdSignIn(account: Account): void;
  rejectNext(kind: WriteKind, code: RejectionCode): void;
}

/**
 * The core server and the sign-in cookie of the browser. A request carries the
 * sign-in that the browser holds at the moment the request leaves.
 */
export function fakeCoreServer(accounts: readonly Account[]): FakeCoreServer {
  const received: ReceivedWrite[] = [];
  const rejections = new Map<WriteKind, RejectionCode>();
  let signedIn: Account | null = null;
  let reachable = true;
  let paused: Promise<void> = Promise.resolve();
  let resume = (): void => undefined;

  async function answer<Data>(handle: () => Answer<Data>): Promise<Answer<Data>> {
    // A request reaches the core server or fails at the moment it leaves.
    const arrives = reachable;
    await paused;
    return arrives ? handle() : { kind: "unreachable" };
  }

  function write(kind: WriteKind, readingSessionId: string, content: unknown): Promise<Answer<null>> {
    const sender = signedIn;
    return answer(() => {
      if (sender === null) {
        return { kind: "notSignedIn" };
      }
      const code = rejections.get(kind);
      if (code !== undefined) {
        rejections.delete(kind);
        return { kind: "rejected", code };
      }
      received.push({ account: sender.name, kind, readingSessionId, content });
      return { kind: "confirmed", data: null };
    });
  }

  return {
    received,
    signIn: (credentials) =>
      answer(() => {
        const account = accounts.find((candidate) => candidate.name === credentials.name);
        if (account === undefined || credentials.password !== PASSWORD) {
          return { kind: "rejected", code: "credentials_rejected" };
        }
        signedIn = account;
        return { kind: "confirmed", data: account };
      }),
    signOut: () =>
      answer(() => {
        signedIn = null;
        return { kind: "confirmed", data: null };
      }),
    getAccount: () => {
      const sender = signedIn;
      return answer(() =>
        sender === null ? { kind: "notSignedIn" } : { kind: "confirmed", data: sender },
      );
    },
    startReadingSession: (readingSessionId, start) => write("start", readingSessionId, start),
    stopReading: (readingSessionId, stop) => write("stop", readingSessionId, stop),
    submitSummary: (readingSessionId, summary) => write("summary", readingSessionId, summary),
    goDown: () => {
      reachable = false;
    },
    comeUp: () => {
      reachable = true;
    },
    pause: () => {
      paused = new Promise((resolve) => {
        resume = resolve;
      });
    },
    resume: () => {
      resume();
      paused = Promise.resolve();
    },
    endSignIn: () => {
      signedIn = null;
    },
    holdSignIn: (account) => {
      signedIn = account;
    },
    rejectNext: (kind, code) => {
      rejections.set(kind, code);
    },
  };
}

/** Let every answer that a fake has given reach the code that waits for it. */
export function settled(): Promise<void> {
  return new Promise((resolve) => {
    setTimeout(resolve, 0);
  });
}
