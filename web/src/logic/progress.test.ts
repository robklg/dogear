import { signal } from "@preact/signals";
import { expect, test } from "vitest";

import { createProgress } from "./progress";

const fox = "fox";

function asked(pagesRead: number | null, pageCount: number | null) {
  const finished: string[] = [];
  const progress = createProgress({
    recorded: signal(null),
    pageCount: signal(null),
    pagesRead: signal(pagesRead),
    pageCountOf: (bookId) => (bookId === fox ? pageCount : null),
    finishBook: (bookId) => {
      finished.push(bookId);
    },
  });
  progress.ask(fox);
  return { progress, finished };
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
  const { progress, finished } = asked(3, 48);
  progress.cancel();
  expect(finished).toEqual([]);
  expect(progress.asked.value).toBeNull();

  progress.ask(fox);
  progress.confirm();
  expect(finished).toEqual([fox]);
  expect(progress.notice.value).toBe("bookFinished");
});
