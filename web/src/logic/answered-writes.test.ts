import { signal } from "@preact/signals";
import { expect, test } from "vitest";

import { onAnswered } from "./answered-writes";
import type { PendingWrite } from "./device-record";

const finish: PendingWrite = { kind: "finish", bookId: "fox", finishedAt: "2026-03-14T16:00:00.000Z" };
const stop: PendingWrite = { kind: "stop", readingSessionId: "one", stoppedAt: "2026-03-14T16:00:00.000Z" };

function device() {
  const accountId = signal<string | null>("bookworm");
  const pendingWrites = signal<readonly PendingWrite[]>([]);
  const told: (readonly PendingWrite[])[] = [];
  onAnswered({ accountId, pendingWrites }, (answered) => told.push(answered));
  return { accountId, pendingWrites, told };
}

test("DEVICE-015 a write that is pending no more is told as answered", () => {
  const { pendingWrites, told } = device();
  pendingWrites.value = [stop, finish];
  pendingWrites.value = [finish];

  expect(told).toEqual([[stop]]);
});

test("DEVICE-004 the writes of another account are not answered ones", () => {
  const { accountId, pendingWrites, told } = device();
  pendingWrites.value = [finish];
  accountId.value = "storyteller";
  pendingWrites.value = [];

  expect(told).toEqual([]);
});
