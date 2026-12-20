import { expect, test } from "vitest";

import { createFaultNotices, faultOf, faults, reportFault, takeFaults, type Fault } from "./faults";

const outsideContract: Fault = { kind: "outsideContract", operation: "listBooks", status: 200 };
const unreadable: Fault = { kind: "unreadableStoredValue", value: "readingSession" };
const refused: Fault = { kind: "storageRefused", action: "write", error: "QuotaExceededError" };

function thrown(): Error {
  const error = new TypeError("Bookworm wrote: a fox outwits a crow");
  error.stack = [
    "TypeError: Bookworm wrote: a fox outwits a crow",
    "    at settle (https://dogear.example/assets/index-1a2b.js:10:15)",
    "    at https://dogear.example/assets/index-1a2b.js:20:5",
    "send@https://dogear.example/assets/index-1a2b.js:30:7",
  ].join("\n");
  return error;
}

test("FAULT-001 a reported fault is recorded once", () => {
  reportFault(outsideContract);
  reportFault(unreadable);
  reportFault({ ...outsideContract });

  expect(faults.value).toEqual([outsideContract, unreadable]);
  expect(takeFaults()).toEqual([outsideContract, unreadable]);
  expect(faults.value).toEqual([]);
});

test("FAULT-001 the record of faults has a bound", () => {
  for (let status = 200; status < 300; status += 1) {
    reportFault({ ...outsideContract, status });
  }

  expect(takeFaults()).toHaveLength(20);
});

test("FAULT-002 the fault of an error holds its name and the places in the code, and no message", () => {
  const fault = faultOf(thrown());

  expect(fault).toEqual({
    kind: "uncaught",
    error: "TypeError",
    frames: [
      "https://dogear.example/assets/index-1a2b.js:10:15",
      "https://dogear.example/assets/index-1a2b.js:20:5",
      "https://dogear.example/assets/index-1a2b.js:30:7",
    ],
  });
  expect(JSON.stringify(fault)).not.toContain("Bookworm");
});

test.each([
  ["a text", "a fox outwits a crow", "string"],
  ["nothing", undefined, "undefined"],
  ["an object without a name", { text: "a fox" }, "object"],
])("FAULT-002 the fault of %s that was thrown holds its type only", (_, value, type) => {
  expect(faultOf(value)).toEqual({ kind: "uncaught", error: type, frames: [] });
});

test("FAULT-001 a fault that a reload repairs is told with the advice to reload", () => {
  const notices = createFaultNotices(() => undefined);
  expect(notices.messages.value).toEqual([]);
  expect(notices.reloadAdvised.value).toBe(false);

  reportFault(outsideContract);
  reportFault(faultOf(thrown()));

  expect(notices.messages.value).toEqual(["faultDefect"]);
  expect(notices.reloadAdvised.value).toBe(true);
  takeFaults();
});

test("FAULT-001 a storage that refuses and a stored value that cannot be read are told without that advice", () => {
  const notices = createFaultNotices(() => undefined);

  reportFault(refused);
  reportFault(unreadable);

  // A reload would lose what the storage did not take.
  expect(notices.messages.value).toEqual(["faultStorage", "faultStoredValue"]);
  expect(notices.reloadAdvised.value).toBe(false);
  takeFaults();
});
