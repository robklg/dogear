import { signal } from "@preact/signals";
import { expect, test } from "vitest";

import type { KnownProgress } from "./book-progress";
import { createProgress, type JustFinished } from "./progress";

const fox = "fox";
const told: KnownProgress = { statistics: [{ key: "reading_sessions", value: 2 }], isWhole: () => true };

function asked(pagesRead: number | null, pageCount: number | null) {
  const finished: string[] = [];
  const opened: (JustFinished | null)[] = [];
  const known = signal<KnownProgress | null>(told);
  const justFinished = signal<JustFinished | null>(null);
  const progress = createProgress({
    recorded: signal(null),
    pageCount: signal(null),
    pagesRead: signal(pagesRead),
    pageCountOf: (bookId) => (bookId === fox ? pageCount : null),
    known,
    justFinished,
    finishBook: (bookId) => {
      finished.push(bookId);
      // As a pending finish does.
      known.value = null;
    },
    open: () => {
      opened.push(justFinished.value);
    },
  });
  progress.ask(fox);
  return { progress, finished, opened, justFinished };
}

test.each([
  [0, 48],
  [35, 48],
])("SCREEN-045 the question names %i pages read of %i, short of three quarters", (pages, count) => {
  expect(asked(pages, count).progress.question.value).toEqual({
    message: "finishBookQuestionPages",
    values: { pages: String(pages), count: String(count) },
  });
});

test.each([
  ["at three quarters", 36, 48],
  ["without a page count", 3, null],
  ["without a book progress", null, 48],
])("SCREEN-045 the question names no number %s", (_case, pages, count) => {
  expect(asked(pages, count).progress.question.value).toEqual({ message: "finishBookQuestion", values: {} });
});

test("SCREEN-045 either answer is taken", () => {
  const { progress, finished, justFinished } = asked(3, 48);
  progress.cancel();
  expect(finished).toEqual([]);
  expect(progress.asked.value).toBeNull();

  progress.ask(fox);
  progress.confirm();
  expect(finished).toEqual([fox]);
  expect(justFinished.value?.bookId).toBe(fox);
});

test("SCREEN-087 a confirmation keeps what was known before the finish, finishes once and opens the celebration", () => {
  const { progress, finished, opened, justFinished } = asked(3, 48);

  progress.confirm();
  progress.confirm();

  expect(finished).toEqual([fox]);
  expect(justFinished.value).toEqual({ bookId: fox, known: told, isNew: true });
  expect(opened).toEqual([justFinished.value]);
});

test("SCREEN-044 SCREEN-087 an answer of not yet finishes and opens nothing", () => {
  const { progress, finished, opened, justFinished } = asked(3, 48);

  progress.cancel();
  progress.confirm();

  expect([finished, opened, justFinished.value]).toEqual([[], [], null]);
});

test("a change of screen forgets what was just finished", () => {
  const { progress, justFinished } = asked(3, 48);
  progress.confirm();

  progress.clear();

  expect(justFinished.value).toBeNull();
});
