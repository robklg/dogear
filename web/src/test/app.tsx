// The browser app on a device, for screen tests: the components on the logic,
// the logic on the fakes.
import { fireEvent, render, screen } from "@testing-library/preact";

import { App } from "../components/App";
import { createLogic, type Account, type Book, type Logic } from "../logic";
import { knownLanguage } from "../mock/language";
import {
  fakeBookId,
  fakeClock,
  fakeCoreServer,
  fakeCovers, fakeCoverStore, fakePhotoScaler, fakePhotoStore,
  fakeCoverPixels,
  fakeHistory,
  fakeScheduler,
  fakeStorage,
  fakeUuidSource,
  PASSWORD,
  type FakeClock,
  type FakeCoreServer,
  type FakeHistory,
  type FakeScheduler,
  type FakeStorage,
} from "./fakes";

export const bookworm: Account = {
  id: "00000000-0000-4000-8000-00000000000a",
  name: "Bookworm",
  role: "reader",
  bookLanguages: [knownLanguage("en"), knownLanguage("fr"), knownLanguage("de")],
  tier: "navigator",
  // A reader without a goal gets the onboarding and not the books.
  goals: ["comprehension"],
};
export const fox: Book = {
  id: fakeBookId(1),
  title: "The Fox and the Crow",
  language: knownLanguage("en"),
  pageCount: 48,
  hasCover: false,
};

export interface OpenApp {
  readonly logic: Logic;
  readonly scheduler: FakeScheduler;
  /** Close the page, as a reader does before a reload. */
  readonly close: () => void;
}

export interface Device {
  readonly server: FakeCoreServer;
  readonly clock: FakeClock;
  /** The storage of the browser. */
  readonly storage: FakeStorage;
  /** The history of the browser: the page that the next `open` shows, and its moves. */
  readonly history: FakeHistory;
  /** Empty the store of photos, as a browser does that needs the space. */
  readonly forgetPhotos: () => void;
  /** Open the browser app on the device and let it ask who is signed in: a first visit or a reload. */
  readonly open: () => Promise<OpenApp>;
}

/** A device of a household with one account, bookworm unless another is given, and the given books. */
export function device(householdBooks: readonly Book[] = [fox], account: Account = bookworm): Device {
  const server = fakeCoreServer([account], householdBooks);
  const storage = fakeStorage();
  const clock = fakeClock();
  const newId = fakeUuidSource();
  const history = fakeHistory("/");
  const photoStore = fakePhotoStore();
  const coverStore = fakeCoverStore();
  return {
    server,
    clock,
    storage,
    history,
    forgetPhotos: () => {
      for (const id of [...photoStore.records.keys()]) {
        void photoStore.delete(id);
      }
    },
    open: async () => {
      const scheduler = fakeScheduler();
      const logic = createLogic({
        api: server,
        covers: fakeCovers,
        photos: fakePhotoScaler(),
        photoStore,
        coverStore,
        coverPixels: fakeCoverPixels(),
        storage,
        history,
        clock,
        scheduler,
        newId,
        bookLanguage: knownLanguage("en"),
        reload: () => undefined,
      });
      const stopFollowing = history.onMove(logic.navigation.follow);
      const { unmount } = render(<App logic={logic} />);
      await logic.wake();
      return {
        logic,
        scheduler,
        close: () => {
          stopFollowing();
          unmount();
        },
      };
    },
  };
}

/** A device on which the core server holds the sign-in of bookworm, with the app open on the listed books. */
export async function deviceOfBookworm(householdBooks?: readonly Book[]): Promise<Device & OpenApp> {
  const made = device(householdBooks);
  made.server.holdSignIn(bookworm);
  const app = await made.open();
  await heading("Books");
  // The book added last is large; each other book is a cover to choose.
  const books = made.server.books;
  const current = books.at(-1);
  if (current !== undefined) {
    await screen.findByRole("button", { name: `Open ${current.title}` });
  }
  for (const book of books.slice(0, -1)) {
    await screen.findByRole("button", { name: `Choose ${book.title}` });
  }
  return { ...made, ...app };
}

/** The level-one heading with this name, once the app shows it. */
export async function heading(name: string): Promise<HTMLElement> {
  return screen.findByRole("heading", { level: 1, name });
}

export function enter(label: string, value: string): void {
  fireEvent.input(screen.getByLabelText(label), { target: { value } });
}

export function choose(label: string, option: string): void {
  const value = screen.getByRole<HTMLOptionElement>("option", { name: option }).value;
  fireEvent.change(screen.getByLabelText(label), { target: { value } });
}

/** Follow the link with this name, as a person does with a plain click. */
export function follow(name: string): void {
  fireEvent.click(screen.getByRole("link", { name }));
}

/** From the books to the screen that finds a book. */
export async function openFindBook(): Promise<void> {
  follow("Add a book");
  await heading("Find your book");
}

/** From the books to the screen that checks a book, by the way of the person who types it in. */
export async function openCheckBook(): Promise<void> {
  await openFindBook();
  follow("Type it in yourself");
  await heading("Check your book");
}

export function press(name: string): void {
  fireEvent.click(screen.getByRole("button", { name }));
}

/** Submit the form with this name as the browser does, and say whether the app kept the browser from sending it. */
export function submitIsHandled(form: string): boolean {
  return !fireEvent.submit(screen.getByRole("form", { name: form }));
}

/** Put the focus on a button and press it, as a reader with a keyboard does. */
export function pressWithFocus(button: HTMLElement): void {
  button.focus();
  fireEvent.click(button);
}

export function valueOf(label: string): string {
  return screen.getByLabelText<HTMLInputElement>(label).value;
}

function textsOf(role: "status" | "alert"): string[] {
  return screen
    .queryAllByRole(role)
    .map((region) => region.textContent)
    .filter((text) => text !== "");
}

/** The live region that says this text, or undefined. */
export function liveRegion(role: "status" | "alert", text: string): HTMLElement | undefined {
  return screen.queryAllByRole(role).find((region) => region.textContent === text);
}

/** What the live regions of the page say, without the empty ones. */
export function said(): { readonly statuses: string[]; readonly alerts: string[] } {
  return { statuses: textsOf("status"), alerts: textsOf("alert") };
}

/** From the books to the screen of the current book. */
export async function openBook(title: string = fox.title): Promise<void> {
  press(`Open ${title}`);
  await heading(title);
}

/** From the books to a running reading session of the current book. */
export async function startReading(title: string = fox.title): Promise<void> {
  await openBook(title);
  press(`Start reading ${title}`);
  await heading("You are reading");
}

/** Stop reading and take no photo of the pages: on to the summary. */
export async function stopReading(): Promise<void> {
  press("Stop reading");
  await heading("Show your pages");
  press("Skip");
  await heading("What did you read?");
}

/** Stop reading where no summary is asked: on to the hand-in. */
export async function stopReadingToHandIn(): Promise<void> {
  press("Stop reading");
  await heading("Show your pages");
  press("Skip");
  await heading("Ready to hand in?");
}

export function signInAsBookworm(): void {
  enter("Name", "Bookworm");
  enter("Password", PASSWORD);
  press("Sign in");
}
