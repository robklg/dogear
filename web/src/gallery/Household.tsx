// The screens of a parent: the app bar with the way to the household, the household, a reader and their settings, and
// the parent's own screens, from the parts of those screens.
import { signal } from "@preact/signals";
import type { ComponentChildren, JSX } from "preact";

import { AppLanguage } from "../components/AppLanguage";
import { BookLanguages } from "../components/BookLanguages";
import { Members } from "../components/HouseholdScreen";
import { SettingsLink } from "../components/ReaderScreen";
import { ReaderSettings } from "../components/ReaderSettingsScreen";
import { Button } from "../components/ui/Button";
import { Cover } from "../components/ui/Cover";
import { EndActions } from "../components/ui/EndActions";
import { Icon } from "../components/ui/Icon";
import { Link } from "../components/ui/Link";
import { Mark } from "../components/ui/Mark";
import { ScreenFrame } from "../components/ui/ScreenFrame";
import { languageCodeOf, type Member, type ReaderMember } from "../logic";

const nothing = (): void => undefined;
const unchanged = async (): Promise<void> => Promise.resolve();
const bookLanguages = ["nl", "en"].flatMap((code) => languageCodeOf(code) ?? []);

const reader: ReaderMember = {
  id: "reader",
  name: "Bookworm",
  role: "reader",
  appLanguage: {
    chosen: signal(""),
    pending: signal(false),
    failure: signal(null),
    clearFailure: nothing,
    choose: unchanged,
  },
  editor: {
    languages: signal(bookLanguages),
    pending: signal(false),
    failure: signal(null),
    clearFailure: nothing,
    add: unchanged,
    remove: unchanged,
  },
  tier: {
    birthDate: signal("2018-03-14"),
    choices: signal([
      { value: "", name: "tierStarter" },
      { value: "explorer", name: "tierExplorer" },
    ] as const),
    chosen: signal(""),
    canAskSummary: signal(false),
    pending: signal(false),
    failure: signal(null),
    clearFailure: nothing,
    setBirthDate: unchanged,
    choose: unchanged,
  },
  appLanguageText: signal("Same as this device"),
  bookLanguageNames: signal(["Dutch", "English"]),
};

const members: readonly Member[] = [
  reader,
  { ...reader, id: "long", name: "Bartholomew-Maximilian the Second Bookworm" },
  { id: "parent", name: "Storyteller", role: "parent" },
  { id: "other", name: "Owl", role: "parent" },
];

function Sample({ name, children }: { readonly name: string; readonly children: ComponentChildren }): JSX.Element {
  return (
    <div class="window" data-sample={name}>
      {children}
    </div>
  );
}

/** The app bar of a parent with the goal vocabulary, which has four ways. */
function AppBar(): JSX.Element {
  return (
    <header>
      <p class="app-name">
        <Mark />
        Dogear
      </p>
      <div class="app-links">
        <Link variant="account" href="/words" name="Your words" open={nothing}>
          <Icon name="words" />
        </Link>
        <Link variant="account" href="/statistics" name="Your progress" open={nothing}>
          <Icon name="graph" />
        </Link>
        <Link variant="account" href="/household" name="The household" current open={nothing}>
          <Icon name="people" />
        </Link>
        <Link variant="account" href="/account" name="Your account" open={nothing}>
          <span aria-hidden="true">S</span>
        </Link>
      </div>
    </header>
  );
}

function SettingsSample({ name, editing }: { readonly name: string; readonly editing: boolean }): JSX.Element {
  return (
    <Sample name={name}>
      <ScreenFrame title="Settings of Bookworm" back={nothing}>
        <ReaderSettings
          reader={reader}
          editing={editing}
          action={editing ? "doneAction" : "readerSettingsEdit"}
          toggle={nothing}
          // Below the heading of the group in the outline of the gallery, which gives it the look of the screen.
          level={3}
        />
      </ScreenFrame>
    </Sample>
  );
}

export function HouseholdSamples(): JSX.Element {
  return (
    <>
      <Sample name="parent-app-bar">
        <AppBar />
      </Sample>
      <Sample name="parent-household">
        <ScreenFrame title="The household" back={nothing}>
          <Members members={members} href="/household/reader" open={nothing} />
        </ScreenFrame>
      </Sample>
      <Sample name="parent-reader">
        <ScreenFrame title="Bookworm" back={nothing}>
          <SettingsLink href="/household/reader/settings" open={nothing} />
        </ScreenFrame>
      </Sample>
      <SettingsSample name="parent-reader-settings" editing={false} />
      <SettingsSample name="parent-reader-settings-edit" editing />
      <Sample name="parent-account">
        <ScreenFrame title="Your account" back={nothing}>
          <p>Hello, Storyteller.</p>
          <AppLanguage editor={reader.appLanguage} />
          <BookLanguages editor={reader.editor} title="Languages of your books" level={3} />
          <EndActions>
            <Button press={nothing}>Sign out</Button>
          </EndActions>
        </ScreenFrame>
      </Sample>
      <Sample name="parent-books">
        <ScreenFrame title="Books" primary={{ label: "Open the book", act: nothing }}>
          <section class="current-book">
            <Cover url={null} title="The Town Mouse and the Country Mouse" size="large" />
            <h2 aria-level={3}>The Town Mouse and the Country Mouse</h2>
            <p class="author">Aesop</p>
          </section>
        </ScreenFrame>
      </Sample>
    </>
  );
}
