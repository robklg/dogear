import { signal } from "@preact/signals";
import { expect, test } from "vitest";

import { fakeScheduler, settled } from "../test/fakes";
import type { Answer } from "./ports";
import { createRead, type ReadPorts } from "./read";

interface Request {
  readonly key: string;
  readonly answer: (answer: Answer<string>) => Promise<void>;
}

/** A read of a text per key, on a core server whose answers a test gives one at a time. */
function reader(options: Partial<Pick<ReadPorts<string, string>, "isFinal" | "kept">> = {}) {
  const scheduler = fakeScheduler();
  const key = signal<string | null>("first");
  const maySend = signal(true);
  const requests: Request[] = [];
  let notSignedIn = 0;
  const read = createRead<string, string>({
    scheduler,
    key,
    maySend,
    request: async (asked) =>
      new Promise((resolve) => {
        requests.push({
          key: asked,
          answer: async (answer) => {
            resolve(answer);
            await settled();
          },
        });
      }),
    onNotSignedIn: () => {
      notSignedIn += 1;
    },
    ...options,
  });
  return {
    read,
    scheduler,
    key,
    maySend,
    requests,
    /** The request that was sent last. */
    last: (): Request => {
      const request = requests.at(-1);
      if (request === undefined) {
        throw new Error("No request was sent.");
      }
      return request;
    },
    notSignedIn: () => notSignedIn,
  };
}

const confirmed = (data: string): Answer<string> => ({ kind: "confirmed", data });
const unreachable: Answer<string> = { kind: "unreachable" };

test("a read asks for its key and holds the value that the core server confirms", async () => {
  const { read, last } = reader();
  expect(read.state.value).toEqual({ kind: "loading" });
  expect(last().key).toBe("first");

  await last().answer(confirmed("a value"));

  expect(read.state.value).toEqual({ kind: "loaded" });
  expect(read.value.value).toBe("a value");
});

/** What the device keeps for a read, by its key. */
function keptValues(start: Readonly<Record<string, string>>) {
  const values = new Map(Object.entries(start));
  const kept = {
    read: (key: string) => values.get(key) ?? null,
    write: (key: string, data: string) => {
      values.set(key, data);
    },
  };
  return { values, kept };
}

test("DEVICE-010 a read starts with the value that the device kept, and keeps what the core server confirms", async () => {
  const { values, kept } = keptValues({ first: "kept" });
  const { read, last } = reader({ kept });
  expect(read.value.value).toBe("kept");
  expect(read.state.value).toEqual({ kind: "loading" });

  await last().answer(unreachable);
  expect(read.value.value).toBe("kept");
  expect(read.state.value).toEqual({ kind: "unreachable" });

  void read.refresh();
  await last().answer(confirmed("a later value"));
  expect(values.get("first")).toBe("a later value");
});

test("DEVICE-010 another key has its own kept value, and an answer for the key before is not kept under it", async () => {
  const { values, kept } = keptValues({ second: "kept for the second" });
  const { read, key, last } = reader({ kept });
  const before = last();

  key.value = "second";
  expect(read.value.value).toBe("kept for the second");
  await before.answer(confirmed("for the first"));

  expect(values.get("second")).toBe("kept for the second");
});

test("DEVICE-010 a change of a value is kept, and a change without a value is not", async () => {
  const { values, kept } = keptValues({});
  const { read, last } = reader({ kept });
  read.update(() => "a part");
  read.update((value) => `${value ?? ""} and another`);
  expect(read.value.value).toBe("a part and another");
  expect(values.size).toBe(0);

  await last().answer(confirmed("whole"));
  await last().answer(confirmed("whole"));
  read.update((value) => `${value ?? ""} and changed`);

  expect(values.get("first")).toBe("whole and changed");
});

test("a read sends nothing without a key or while it may not send", async () => {
  const { read, key, maySend, requests } = reader();
  key.value = null;
  expect(read.state.value).toEqual({ kind: "idle" });
  await requests[0]?.answer(confirmed("a value"));

  maySend.value = false;
  key.value = "second";

  expect(read.state.value).toEqual({ kind: "idle" });
  expect(read.value.value).toBeNull();
  expect(requests.map((request) => request.key)).toEqual(["first"]);
});

test("an unanswered request is repeated further apart each time, and the value stays", async () => {
  const { read, scheduler, last, requests } = reader();
  await last().answer(confirmed("a value"));
  const asked = read.refresh();
  await last().answer(unreachable);
  await asked;

  expect(read.state.value).toEqual({ kind: "unreachable" });
  expect(read.value.value).toBe("a value");
  expect(scheduler.delays()).toEqual([1_000]);
  scheduler.runNext();
  await last().answer(unreachable);
  expect(scheduler.delays()).toEqual([2_000]);
  expect(requests).toHaveLength(3);
});

test("a wake repeats an unanswered request at once", async () => {
  const { read, scheduler, last, requests } = reader();
  await last().answer(unreachable);

  const woken = read.wake();
  await last().answer(confirmed("a value"));
  await woken;

  expect(requests).toHaveLength(2);
  expect(read.value.value).toBe("a value");
  expect(scheduler.delays()).toEqual([]);
});

test("a refusal is held with its code and is not repeated", async () => {
  const { read, scheduler, last } = reader();

  await last().answer({ kind: "rejected", code: "reading_session_unknown" });

  expect(read.state.value).toEqual({ kind: "refused", code: "reading_session_unknown" });
  expect(scheduler.delays()).toEqual([]);
});

test("an answer 'not signed in' is passed on and not repeated", async () => {
  const { scheduler, last, notSignedIn } = reader();

  await last().answer({ kind: "notSignedIn" });

  expect(notSignedIn()).toBe(1);
  expect(scheduler.delays()).toEqual([]);
});

test("one request at a time, and an answer to an earlier key counts for nothing", async () => {
  const { read, key, requests } = reader();

  key.value = "second";
  expect(requests.map((request) => request.key)).toEqual(["first"]);
  expect(read.state.value).toEqual({ kind: "loading" });

  await requests[0]?.answer(confirmed("the first value"));
  expect(read.value.value).toBeNull();
  expect(requests.map((request) => request.key)).toEqual(["first", "second"]);
  await requests[1]?.answer(confirmed("the second value"));
  expect(read.value.value).toBe("the second value");
});

test("a value is asked for again when the read may send again", async () => {
  const { read, maySend, last, requests } = reader();
  await last().answer(confirmed("a value"));

  maySend.value = false;
  maySend.value = true;

  expect(requests).toHaveLength(2);
  expect(read.state.value).toEqual({ kind: "loaded" });
});

test("a value that is not final is asked for again further apart each time, and a final one is not", async () => {
  const { read, scheduler, maySend, last, requests } = reader({ isFinal: (data) => data === "final" });
  await last().answer(confirmed("not yet"));
  expect(read.state.value).toEqual({ kind: "loaded" });
  expect(scheduler.delays()).toEqual([1_000]);

  scheduler.runNext();
  await last().answer(confirmed("final"));
  maySend.value = false;
  maySend.value = true;

  expect(read.value.value).toBe("final");
  expect(scheduler.delays()).toEqual([]);
  expect(requests).toHaveLength(2);
});

test("a value that the page changed is not replaced by an answer that was asked for before", async () => {
  const { read, last, requests } = reader();
  await last().answer(confirmed("old"));
  const asked = read.refresh();

  read.update((value) => `${value ?? ""} and new`);
  await last().answer(confirmed("old"));

  expect(read.value.value).toBe("old and new");
  expect(requests).toHaveLength(3);
  await last().answer(confirmed("old and new"));
  await asked;
  expect(read.value.value).toBe("old and new");
});
