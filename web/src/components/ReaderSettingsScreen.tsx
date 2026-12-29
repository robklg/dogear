import type { JSX } from "preact";

import type { Logic, ReaderMember } from "../logic";
import { fill, messages, type MessageKey } from "../messages";
import { AppLanguage } from "./AppLanguage";
import { BookLanguages } from "./BookLanguages";
import { HouseholdNotice } from "./HouseholdScreen";
import { TierSettings } from "./TierSettings";
import { Button } from "./ui/Button";
import { Alert } from "./ui/Notice";
import { ScreenFrame } from "./ui/ScreenFrame";

/** The languages of a reader as text, and why a change that was made before Done was not stored. */
function Values({ reader, level }: { readonly reader: ReaderMember; readonly level: 2 | 3 }): JSX.Element {
  const text = messages.value;
  const Heading = level === 2 ? "h2" : "h3";
  return (
    <>
      <Heading>{text.appLanguageLabel}</Heading>
      <p>{reader.appLanguageText.value}</p>
      <Alert message={reader.appLanguage.failure.value} />
      <Heading>{fill(text.bookLanguagesOf, { name: reader.name })}</Heading>
      <ul>
        {reader.bookLanguageNames.value.map((name) => (
          <li key={name}>{name}</li>
        ))}
      </ul>
      <Alert message={reader.editor.failure.value} />
    </>
  );
}

interface SettingsProps {
  readonly reader: ReaderMember;
  readonly editing: boolean;
  /** What the button that starts and ends the editing says. */
  readonly action: MessageKey;
  readonly toggle: () => void;
  /** The level of the headings of the languages. */
  readonly level: 2 | 3;
}

/** The languages, changed after a step, and then the birth date and the tier. */
export function ReaderSettings({ reader, editing, action, toggle, level }: SettingsProps): JSX.Element {
  const text = messages.value;
  return (
    <>
      <section class="part">
        {editing ? (
          <div class="languages">
            <AppLanguage editor={reader.appLanguage} />
            <BookLanguages editor={reader.editor} title={fill(text.bookLanguagesOf, { name: reader.name })} level={level} />
          </div>
        ) : (
          <div class="languages">
            <Values reader={reader} level={level} />
          </div>
        )}
        <p class="hint">{fill(text.readerSettingsNote, { name: reader.name })}</p>
        <Button press={toggle}>{text[action]}</Button>
      </section>
      <section class="part tier">
        <TierSettings editor={reader.tier} />
      </section>
    </>
  );
}

export function ReaderSettingsScreen({ logic }: { readonly logic: Logic }): JSX.Element {
  const text = messages.value;
  const { household, navigation } = logic;
  const reader = household.reader.value;
  return (
    <ScreenFrame
      title={reader === null ? text.roleReader : fill(text.readerSettingsTitle, { name: reader.name })}
      back={navigation.back}
    >
      <HouseholdNotice household={household} />
      {reader === null ? null : (
        <ReaderSettings
          reader={reader}
          editing={household.editing.value}
          action={household.editAction.value}
          toggle={household.toggleEditing}
          level={2}
        />
      )}
    </ScreenFrame>
  );
}
