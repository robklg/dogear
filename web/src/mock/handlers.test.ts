// What the random answers of the mock API never hold.
import { expect, test } from "vitest";

import * as api from "../api";
import { knownLanguage } from "./language";

const id = "00000000-0000-4000-8000-000000000001";
const moment = "2026-03-14T10:00:00.000Z";

test("SES-021 a random reading session holds no book, day or unknown words", async () => {
  const answers = [
    async () => api.getReadingSession(id),
    async () => api.startReadingSession(id, { bookId: id, startedAt: moment }),
    async () => api.stopReading(id, { stoppedAt: moment }),
  ];

  // Each optional property of a random answer is there about half the time.
  for (let nth = 0; nth < 20; nth += 1) {
    for (const ask of answers) {
      const answer = await ask();
      expect(answer.kind).toBe("confirmed");
      if (answer.kind === "confirmed") {
        expect(Object.keys(answer.data)).not.toContain("book");
        expect(Object.keys(answer.data)).not.toContain("day");
        expect(Object.keys(answer.data)).not.toContain("unknownWords");
      }
    }
  }
});

test("SES-021 the mock API answers a parent about one reading session with its book and day", async () => {
  const answer = await api.getReadingSessionOfReader(id, id);

  expect(answer).toMatchObject({
    kind: "confirmed",
    data: { id, day: "2026-03-14", book: { language: knownLanguage("en") } },
  });
});
