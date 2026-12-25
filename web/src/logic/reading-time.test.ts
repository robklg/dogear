import { describe, expect, test } from "vitest";

import { createTimeEditor, timeShown, type TimeShown } from "./reading-time";

const SESSION = {
  id: "session",
  startedAt: "2026-03-14T16:00:00Z",
  stoppedAt: "2026-03-14T17:40:30Z",
};
const NONE: ReadonlyMap<string, number> = new Map();

function shown(recorded?: { minutes: number; asked: boolean }, stated = NONE): TimeShown {
  const found = timeShown(SESSION, recorded, stated, "en");
  if (found === null) {
    throw new Error("expected a reading time");
  }
  return found;
}

describe("timeShown", () => {
  test("SCREEN-040 is the time of the timer while the core server has told none", () => {
    expect(shown()).toMatchObject({ timer: 100, minutes: 100, question: null });
  });

  test("SCREEN-040 is what the core server counts", () => {
    expect(shown({ minutes: 30, asked: false })).toMatchObject({ timer: 100, minutes: 30, question: null });
  });

  test("SCREEN-040 is what the reader stated, before the core server has it", () => {
    const stated = new Map([["session", 40]]);

    expect(shown({ minutes: 20, asked: true }, stated)).toMatchObject({ minutes: 40, question: null });
  });

  test("SCREEN-041 asks where the core server took the likely time", () => {
    expect(shown({ minutes: 20, asked: true }).question).toEqual({
      minutes: 20,
      line: { message: "timeRanLong", values: { timer: "1 hour and 40 minutes", time: "20 minutes" } },
      yes: { message: "timeYesAction", values: { time: "20 minutes" } },
    });
  });

  test("SCREEN-040 is nothing for a timer under a minute", () => {
    const short = { ...SESSION, stoppedAt: "2026-03-14T16:00:59Z" };

    expect(timeShown(short, undefined, NONE, "en")).toBeNull();
  });
});

describe("the editor of a reading time", () => {
  function editor() {
    const stated: [string, number][] = [];
    return { stated, ...createTimeEditor((id, minutes) => stated.push([id, minutes])) };
  }

  test("SCREEN-040 opens with the time that counts", () => {
    const { open, panel } = editor();

    open(shown({ minutes: 20, asked: false }));

    expect(panel.value).toEqual({ readingSessionId: "session", value: "20", timer: "100", refused: false });
  });

  test.each(["1", "100", " 35 "])("SCREEN-040 states %j and closes", (value) => {
    const { open, type, save, panel, stated } = editor();
    open(shown());

    type(value);
    save();

    expect(stated).toEqual([["session", Number(value)]]);
    expect(panel.value).toBeNull();
  });

  test.each(["", "0", "101", "-5", "2.5", "ten"])("SCREEN-040 refuses %j and stays", (value) => {
    const { open, type, save, panel, stated } = editor();
    open(shown());

    type(value);
    save();

    expect(stated).toEqual([]);
    expect(panel.value).toMatchObject({ value, refused: true });
  });

  test("SCREEN-040 drops the refusal at the next key, and states nothing on close", () => {
    const { open, type, save, close, panel, stated } = editor();
    open(shown());
    type("0");
    save();

    type("5");

    expect(panel.value).toMatchObject({ refused: false });
    close();
    expect(panel.value).toBeNull();
    expect(stated).toEqual([]);
  });

  test("SCREEN-041 states the likely time or the timer at once", () => {
    const { take, stated } = editor();

    take("session", 20);

    expect(stated).toEqual([["session", 20]]);
  });
});
