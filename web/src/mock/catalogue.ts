// The books of the catalogue that the stand-ins know, with the fable titles
// that the tests use. The real catalogue is outside the instance; a stand-in
// never reaches it.
import type { LanguageCode } from "../logic/languages";
import type { Candidate, CandidatePage } from "../logic/ports";
import { knownLanguage } from "./language";

export const CATALOGUE: readonly Candidate[] = [
  {
    title: "The Fox and the Crow",
    author: "Aesop",
    authors: ["Aesop"],
    language: knownLanguage("en"),
    publisher: "Athenaeum",
    year: 2012,
    pageCount: 48,
    otherPageCounts: [52],
    coverId: "8461797",
  },
  {
    title: "The Fox and the Crow",
    author: "Jean de La Fontaine",
    authors: ["Jean de La Fontaine"],
    language: knownLanguage("fr"),
    year: 1668,
    otherPageCounts: [],
  },
  {
    title: "The Tortoise and the Hare",
    author: "Aesop",
    authors: ["Aesop"],
    language: knownLanguage("en"),
    pageCount: 32,
    otherPageCounts: [],
    coverId: "2514003",
  },
  {
    title: "De Ilias",
    author: "Homerus",
    authors: ["Homerus"],
    translator: "Carel Vosmaer",
    language: knownLanguage("nl"),
    otherPageCounts: [],
  },
  // Twelve more, to page through: "tale" finds them, seven in English and five in Dutch.
  ...Array.from({ length: 12 }, (_, nth): Candidate => {
    const dutch = nth >= 7;
    const authors = nth % 3 === 0 ? ["Anna Tale", "Bram Tale"] : ["Anna Tale"];
    return {
      title: `A Tale of ${String(nth + 1)} Owls`,
      author: authors.join(", "),
      authors,
      language: knownLanguage(dutch ? "nl" : "en"),
      pageCount: 20 + nth,
      otherPageCounts: [],
    };
  }),
];

/** The most candidates on a page. The core server holds the bound. */
export const PAGE_SIZE = 5;

/** What the catalogue is asked beside the text. The core server has checked it. */
export interface Narrowing {
  readonly language: LanguageCode | null;
  /** The name of an author, as the catalogue spells it. */
  readonly author: string | null;
  readonly page: number;
}

/** The page of candidates whose title or author holds the text, the best match first, and whether a next page exists. */
export function candidatesFor(text: string, { language, author, page }: Narrowing): CandidatePage {
  const wanted = text.toLowerCase();
  const matches = CATALOGUE.filter(
    ({ title, author: written, authors, language: spoken }) =>
      (title.toLowerCase().includes(wanted) || (written ?? "").toLowerCase().includes(wanted)) &&
      (language === null || spoken === language) &&
      (author === null || authors.some((name) => name.toLowerCase() === author.toLowerCase())),
  );
  return {
    candidates: matches.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE),
    more: matches.length > page * PAGE_SIZE,
  };
}

/** Whether the catalogue has the cover. */
export function knowsCover(coverId: string): boolean {
  return CATALOGUE.some((candidate) => candidate.coverId === coverId);
}
