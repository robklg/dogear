// Ways to the words screen and past it, for the tests of the unknown words.
import { screen } from "@testing-library/preact";

import type { Account } from "../logic";
import { bookworm, device, heading, press, startReading, type Device, type OpenApp } from "./app";
import { pagePhoto, settled } from "./fakes";

export const WORDS_TITLE = "Which words were new to you?";

/** Bookworm with the goal vocabulary, and no other, so no summary is asked. */
export const wordReader: Account = { ...bookworm, goals: ["vocabulary"] };

const MINUTE = 60_000;

/** A device on which the word reader reads the current book, with the app open. */
export async function deviceOfWordReader(account: Account = wordReader): Promise<Device & OpenApp> {
  const made = device(undefined, account);
  made.server.holdSignIn(account);
  const app = await made.open();
  await screen.findByRole("button", { name: "Open The Fox and the Crow" });
  return { ...made, ...app };
}

/** From the books to the photos of a reading session of twenty minutes. */
export async function readToThePages(made: Device): Promise<void> {
  await startReading();
  made.clock.advance(20 * MINUTE);
  press("Stop reading");
  await heading("Show your pages");
}

export async function photographAPage(made: OpenApp): Promise<void> {
  made.logic.scanning.add(pagePhoto());
  await settled();
}

/** Read, photograph a page and go on to the words. */
export async function readToTheWords(made: Device & OpenApp): Promise<void> {
  await readToThePages(made);
  await photographAPage(made);
  press("Done");
  await heading(WORDS_TITLE);
}

/** A chip with this word. */
export function chip(word: string): HTMLElement {
  return screen.getByRole("button", { name: word });
}

export function isPressed(word: string): boolean {
  return chip(word).getAttribute("aria-pressed") === "true";
}

/** From the words to the screen of the submitted reading session, without a summary. */
export async function handIn(leaveWords: string): Promise<void> {
  press(leaveWords);
  await heading("Ready to hand in?");
  press("Hand in");
  await heading("Well done!");
}
