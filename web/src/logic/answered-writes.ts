// Which writes of the device the core server has answered. The device forgets
// such a write, so a feature that shows a value of the core server takes in
// what it changed, or asks the core server again.
import type { PendingWrite } from "./device-record";
import type { Reading } from "./reading";

function nameOf(write: PendingWrite): string {
  if (write.kind === "answer") {
    return `${write.kind} ${write.readingSessionId} ${write.questionId}`;
  }
  // Reading on turns a waiting stop into the list of reading intervals, which answers nothing.
  const kind = write.kind === "timer" ? "stop" : write.kind;
  return `${kind} ${write.kind === "finish" ? write.bookId : write.readingSessionId}`;
}

/** Call the listener with the writes that are pending no more, each time there are some of the same account. */
export function onAnswered(
  reading: Pick<Reading, "accountId" | "pendingWrites">,
  listener: (answered: readonly PendingWrite[]) => void,
): void {
  let account = reading.accountId.peek();
  let before = reading.pendingWrites.peek();
  reading.pendingWrites.subscribe((writes) => {
    const names = new Set(writes.map(nameOf));
    const answered = account === reading.accountId.peek() ? before.filter((write) => !names.has(nameOf(write))) : [];
    account = reading.accountId.peek();
    before = writes;
    if (answered.length > 0) {
      listener(answered);
    }
  });
}
