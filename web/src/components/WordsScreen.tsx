import type { JSX } from "preact";
import { useId, useRef } from "preact/hooks";

import { LONGEST_WORD, MOST_WORDS_NAMED, type Logic, type WordChip, type WordChips, type WordNaming } from "../logic";
import { fill, messages } from "../messages";
import { readOnOf } from "./read-on";
import { Button } from "./ui/Button";
import { Chip } from "./ui/Chip";
import { TextField } from "./ui/Field";
import { ScreenFrame } from "./ui/ScreenFrame";

const count = { count: String(MOST_WORDS_NAMED) };

interface WordFieldProps {
  readonly draft: string;
  readonly language: string | null;
  readonly full: boolean;
  readonly change: (text: string) => void;
  readonly add: () => void;
}

/** The field for a word, with its "Add". The focus stays in the field, so the next word can be typed. */
export function WordField({ draft, language, full, change, add }: WordFieldProps): JSX.Element {
  const text = messages.value;
  const field = useRef<HTMLInputElement>(null);
  return (
    <form
      class="word-field"
      onSubmit={(event) => {
        event.preventDefault();
        add();
        field.current?.focus();
      }}
    >
      <TextField
        label={text.wordsField}
        value={draft}
        onChange={change}
        field={field}
        autocomplete="off"
        autocapitalize="none"
        lang={language ?? undefined}
        maxLength={LONGEST_WORD}
      />
      <Button sendsForm unavailable={full}>
        {text.wordsAddAction}
      </Button>
    </form>
  );
}

interface GroupProps {
  readonly group: WordChips;
  readonly language: string | null;
  readonly toggle: (chip: WordChip) => void;
  /** The level of the heading of the group. */
  readonly heading?: "h2" | "h3";
}

/** The chips of one way of naming a word, under its heading where it has one. */
export function WordGroup({ group, language, toggle, heading: Title = "h2" }: GroupProps): JSX.Element {
  const id = useId();
  const chips = (
    <div class="chips" role="group" aria-labelledby={group.heading === null ? undefined : id}>
      {group.chips.map((chip) => (
        <Chip
          key={chip.text}
          label={chip.text}
          language={language}
          pressed={chip.pressed}
          unavailable={chip.unavailable}
          press={() => {
            toggle(chip);
          }}
        />
      ))}
    </div>
  );
  return group.heading === null ? (
    chips
  ) : (
    <div>
      <Title id={id} class="part-title">
        {messages.value[group.heading]}
      </Title>
      {chips}
    </div>
  );
}

/** What the screen shows: the words of the device and of the core server, or a sample of them. */
export interface WordsShown {
  readonly naming: Pick<
    WordNaming,
    "hint" | "notice" | "full" | "groups" | "draft" | "language" | "changeDraft" | "add" | "toggle"
  >;
  readonly heading?: "h2" | "h3";
}

export function Words({ naming, heading }: WordsShown): JSX.Element {
  const text = messages.value;
  const language = naming.language.value;
  const notice = naming.notice.value;
  return (
    <>
      <p>{fill(text[naming.hint.value], count)}</p>
      <WordField
        draft={naming.draft.value}
        language={language}
        full={naming.full.value}
        change={naming.changeDraft}
        add={naming.add}
      />
      {naming.groups.value.map((group) => (
        <WordGroup
          key={group.way}
          group={group}
          language={language}
          toggle={naming.toggle}
          {...(heading === undefined ? {} : { heading })}
        />
      ))}
      <p role="status" class="hint">
        {naming.full.value ? fill(text.wordsFull, count) : ""}
      </p>
      <p role="status" class="hint">
        {notice === null ? "" : text[notice]}
      </p>
    </>
  );
}

export function WordsScreen({ logic }: { readonly logic: Logic }): JSX.Element {
  const text = messages.value;
  const naming = logic.wordNaming;
  return (
    <ScreenFrame
      title={text.wordsTitle}
      back={naming.back}
      later={logic.view.finishLater}
      readOn={readOnOf(logic)}
      primary={{ label: text[naming.primaryLabel.value], act: naming.finish }}
    >
      <Words naming={naming} />
    </ScreenFrame>
  );
}
