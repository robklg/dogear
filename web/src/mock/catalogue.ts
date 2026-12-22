// The books of the catalogue that the stand-ins know, with the fable titles
// that the tests use. The real catalogue is outside the instance; a stand-in
// never reaches it.
import type { Candidate } from "../logic/ports";
import { knownLanguage } from "./language";

export const CATALOGUE: readonly Candidate[] = [
  {
    title: "The Fox and the Crow",
    author: "Aesop",
    language: knownLanguage("en"),
    pageCount: 48,
    otherPageCounts: [52],
    coverId: "8461797",
  },
  { title: "The Fox and the Crow", author: "Jean de La Fontaine", language: knownLanguage("fr"), otherPageCounts: [] },
  {
    title: "The Tortoise and the Hare",
    author: "Aesop",
    language: knownLanguage("en"),
    pageCount: 32,
    otherPageCounts: [],
    coverId: "2514003",
  },
];

/** The candidates whose title or author holds the text, the best match first. */
export function candidatesFor(text: string): Candidate[] {
  const wanted = text.toLowerCase();
  return CATALOGUE.filter(
    ({ title, author }) => title.toLowerCase().includes(wanted) || (author ?? "").toLowerCase().includes(wanted),
  ).slice(0, 5);
}

/** Whether the catalogue has the cover. */
export function knowsCover(coverId: string): boolean {
  return CATALOGUE.some((candidate) => candidate.coverId === coverId);
}
