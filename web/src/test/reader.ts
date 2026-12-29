// A household with a parent and a reader who has read, for the tests of what a parent is told of a reader.
import { knownLanguage } from "../mock/language";
import type { Account, Skill } from "../logic";
import { fakeCoreServer, type FakeCoreServer } from "./fakes";

export const storyteller: Account = {
  id: "00000000-0000-4000-8000-00000000000c",
  name: "Storyteller",
  role: "parent",
  bookLanguages: [knownLanguage("en")],
  tier: "navigator",
  goals: [],
};
export const otherParent: Account = { ...storyteller, id: "00000000-0000-4000-8000-00000000000d", name: "Teller" };
export const child: Account = {
  id: "00000000-0000-4000-8000-00000000000a",
  name: "Bookworm",
  role: "reader",
  bookLanguages: [knownLanguage("en")],
  tier: "navigator",
  goals: ["comprehension"],
};
export const sibling: Account = { ...child, id: "00000000-0000-4000-8000-00000000000b", name: "Alice" };

export function householdServer(): FakeCoreServer {
  return fakeCoreServer([storyteller, child, sibling, otherParent]);
}

export interface Read {
  /** The day of the reading session, as `YYYY-MM-DD`. */
  readonly day: string;
  readonly minutes?: number;
  readonly title?: string;
  readonly language?: "en" | "nl";
  /** Photograph a page, which gives the bookmark a page number. */
  readonly scanned?: boolean;
  /** Leave the reading session stopped and not handed in. */
  readonly unfinished?: boolean;
  /** The goals at its start. Without the goal vocabulary no unknown word is taken. */
  readonly goals?: readonly Skill[];
  /** Hand in with this summary. */
  readonly summary?: string;
  /** The unknown words of the hand-in. */
  readonly words?: readonly string[];
}

let made = 0;

async function handIn(server: FakeCoreServer, id: string, { summary, words }: Read, at: string): Promise<void> {
  const named =
    words === undefined ? {} : { unknownWords: words.map((text) => ({ text, way: "typed" as const })) };
  if (summary === undefined) {
    await server.completeWithoutSummary(id, { completedAt: at, ...named });
  } else {
    await server.submitSummary(id, { text: summary, writtenAt: at, ...named });
  }
}

/** A reading session of an account, as it reads on its own device. The sign-in ends afterwards. */
export async function read(server: FakeCoreServer, account: Account, reading: Read): Promise<string> {
  const { day, minutes = 20, title = "The Fox and the Crow", language = "en", scanned, unfinished } = reading;
  server.holdSignIn(account);
  const listed = await server.listBooks();
  let bookId = listed.kind === "confirmed" ? listed.data.find((book) => book.title === title)?.id : undefined;
  if (bookId === undefined) {
    const added = await server.addBook({ title, author: "Aesop", language: knownLanguage(language), pageCount: 48 });
    bookId = added.kind === "confirmed" ? added.data.id : "";
  }
  made += 1;
  const id = `00000000-0000-4000-8000-${String(made).padStart(12, "0")}`;
  const startedAt = `${day}T10:00:00.000Z`;
  const stoppedAt = new Date(Date.parse(startedAt) + minutes * 60_000).toISOString();
  await server.startReadingSession(id, {
    bookId,
    startedAt,
    ...(reading.goals === undefined ? {} : { goals: reading.goals }),
  });
  await server.stopReading(id, { stoppedAt });
  if (scanned === true) {
    await server.scanPages(
      id,
      `${id.slice(0, -12)}f${id.slice(-11)}`,
      { bytes: new Uint8Array([255, 216, 255]), mediaType: "image/jpeg" },
      stoppedAt,
    );
  }
  if (unfinished !== true) {
    await handIn(server, id, reading, stoppedAt);
  }
  server.endSignIn();
  return bookId;
}
