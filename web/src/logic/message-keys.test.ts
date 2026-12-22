import { expect, test } from "vitest";

import { locale, locales, messages } from "../messages";
import { failureMessage, rejectionMessage } from "./message-keys";
import { isRejectionCode, problemCodes } from "./ports";

const rejectionCodes = problemCodes.filter(isRejectionCode);

test.each(locales)("every rejection code has a message of its own in the locale %s", (code) => {
  locale.value = code;

  const texts = rejectionCodes.map((rejection) => messages.value[rejectionMessage[rejection]]);

  expect(texts.every((text) => text.trim() !== "")).toBe(true);
  expect(new Set(texts).size).toBe(rejectionCodes.length);
});

test("a confirmed request has no message of a failure", () => {
  expect(failureMessage({ kind: "confirmed", data: null })).toBeNull();
});

test("a rejected request has the message of its code", () => {
  expect(failureMessage({ kind: "rejected", code: "book_title_blank" })).toBe(
    rejectionMessage.book_title_blank,
  );
});

test("an unanswered request has a message that asks to try again", () => {
  expect(failureMessage({ kind: "unreachable" })).toBe("tryAgainLater");
});
