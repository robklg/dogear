import { signal } from "@preact/signals";
import { expect, test } from "vitest";

import { createBookDeletion } from "./book-deletion";
import type { Answer } from "./ports";

interface Made {
  readonly deletion: ReturnType<typeof createBookDeletion>;
  readonly sent: string[];
  readonly deleted: string[];
}

interface Signed {
  readonly accountId?: string | null;
  readonly isParent?: boolean;
  readonly unsent?: boolean;
}

function made(answer: Answer<unknown>, { accountId = "bookworm", isParent = false, unsent = false }: Signed = {}): Made {
  const sent: string[] = [];
  const deleted: string[] = [];
  const deletion = createBookDeletion({
    api: {
      deleteBook: async (bookId) => {
        sent.push(bookId);
        return Promise.resolve(answer);
      },
    },
    accountId: signal(accountId),
    isParent: signal(isParent),
    holdsUnsent: () => unsent,
    onDeleted: (bookId) => deleted.push(bookId),
    onNotSignedIn: () => undefined,
  });
  return { deletion, sent, deleted };
}

test("SCREEN-042 nothing is sent before the person says yes, or after they say no", async () => {
  const { deletion, sent } = made({ kind: "confirmed", data: undefined });

  deletion.ask("fox");
  deletion.cancel();
  await deletion.confirm();

  expect(sent).toEqual([]);
});

test("SCREEN-042 a book that the core server does not know is deleted already", async () => {
  const { deletion, deleted } = made({ kind: "rejected", code: "book_unknown" });

  deletion.ask("fox");
  await deletion.confirm();

  expect(deleted).toEqual(["fox"]);
  expect(deletion.failure.value).toBeNull();
});

test("SCREEN-042 nothing is sent before the sign-in is confirmed", async () => {
  const { deletion, sent } = made({ kind: "confirmed", data: undefined }, { accountId: null });

  deletion.ask("fox");
  await deletion.confirm();

  expect(sent).toEqual([]);
  expect(deletion.failure.value).toEqual({ bookId: "fox", message: "tryAgainLater" });
});

test("SCREEN-042 a book with reading that is not yet saved is not deleted", async () => {
  const { deletion, sent } = made({ kind: "confirmed", data: undefined }, { unsent: true });

  deletion.ask("fox");
  await deletion.confirm();

  expect(sent).toEqual([]);
  expect(deletion.failure.value).toEqual({ bookId: "fox", message: "deleteBookUnsent" });
});

test("SCREEN-042 a parent is told that the book goes for everyone", () => {
  const { deletion } = made({ kind: "unreachable" }, { isParent: true });

  expect(deletion.question.value).toBe("deleteBookQuestionParent");
});
