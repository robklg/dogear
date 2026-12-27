// The fields of a form: each has a label, and may have a hint that describes it.
import type { ComponentChildren, InputHTMLAttributes, JSX, Ref } from "preact";
import { useId } from "preact/hooks";

interface FieldProps {
  readonly label: string;
  readonly hint?: string | undefined;
  /** The hint stands under the label, above the control: for a field that grows, so the hint stays in view. */
  readonly hintFirst?: boolean | undefined;
  readonly value: string;
  readonly onChange: (value: string) => void;
}

/** What the element of a field takes from its label and its hint. */
interface Described {
  readonly id: string;
  readonly "aria-describedby": string | undefined;
}

interface LabelledProps extends Pick<FieldProps, "label" | "hint" | "hintFirst"> {
  readonly children: (described: Described) => ComponentChildren;
}

function Hint({ id, hint }: { readonly id: string; readonly hint: string | undefined }): JSX.Element | null {
  return hint === undefined ? null : (
    <p id={id} class="hint">
      {hint}
    </p>
  );
}

function Labelled({ label, hint, hintFirst, children }: LabelledProps): JSX.Element {
  const id = useId();
  const hintId = `${id}-hint`;
  const hintElement = <Hint id={hintId} hint={hint} />;
  return (
    <div class="field">
      <label for={id}>{label}</label>
      {hintFirst === true ? hintElement : null}
      {children({ id, "aria-describedby": hint === undefined ? undefined : hintId })}
      {hintFirst === true ? null : hintElement}
    </div>
  );
}

type InputAttributes = Pick<
  InputHTMLAttributes,
  "autocomplete" | "inputmode" | "autocapitalize" | "spellcheck" | "lang" | "maxLength"
>;

interface TextFieldProps extends FieldProps, InputAttributes {
  /** The field hides what a person types. */
  readonly secret?: boolean;
  /** The element of the field, for a screen that moves the focus to it. */
  readonly field?: Ref<HTMLInputElement>;
}

export function TextField({ label, hint, field, onChange, secret, ...rest }: TextFieldProps): JSX.Element {
  // Two objects, because the types of Preact tie the type of an input to its roles.
  const kind = secret === true ? ({ type: "password" } as const) : ({ type: "text" } as const);
  return (
    <Labelled label={label} hint={hint}>
      {(described) => (
        <input
          {...described}
          {...rest}
          {...kind}
          ref={field ?? null}
          onInput={(event) => {
            onChange(event.currentTarget.value);
          }}
        />
      )}
    </Labelled>
  );
}

/**
 * A field for a day of the calendar, as YYYY-MM-DD. The browser shows it in the form of the device.
 *
 * It tells a value when the person leaves it or presses Enter: while they type,
 * the browser gives a date for each digit, and none for a part that is erased.
 */
export function DateField({ label, hint, value, onChange }: FieldProps): JSX.Element {
  const commit = (field: HTMLInputElement): void => {
    // A date that is left incomplete is not the wish to clear it, so the field shows the value again.
    if (field.validity.badInput) {
      field.value = value;
    } else {
      onChange(field.value);
    }
  };
  return (
    <Labelled label={label} hint={hint}>
      {(described) => (
        <input
          {...described}
          type="date"
          value={value}
          onBlur={(event) => {
            commit(event.currentTarget);
          }}
          onKeyDown={(event) => {
            if (event.key === "Enter") {
              commit(event.currentTarget);
            }
          }}
        />
      )}
    </Labelled>
  );
}

const VISIBLE_ROWS = 8;

interface TextAreaProps extends FieldProps {
  /** How much the text may still hold, under the field. It changes at each key, so it is no live region. */
  readonly room?: string | undefined;
}

/** A field for a text of several lines. */
export function TextArea({ label, hint, hintFirst, room, value, onChange }: TextAreaProps): JSX.Element {
  return (
    <Labelled label={label} hint={hint} hintFirst={hintFirst}>
      {(described) => (
        <>
          <textarea
            {...described}
            rows={VISIBLE_ROWS}
            value={value}
            onInput={(event) => {
              onChange(event.currentTarget.value);
            }}
          />
          {room === undefined ? null : <p class="hint">{room}</p>}
        </>
      )}
    </Labelled>
  );
}

interface CheckFieldProps {
  readonly label: string;
  readonly checked: boolean;
  /** A tap. The field shows the value that it is given, so it changes when the logic takes the tap. */
  readonly onToggle: () => void;
}

/** A choice that is on or off. The whole row, with its label, can be tapped. */
export function CheckField({ label, checked, onToggle }: CheckFieldProps): JSX.Element {
  return (
    <label class="check">
      <input
        type="checkbox"
        checked={checked}
        onChange={(event) => {
          event.currentTarget.checked = checked;
          onToggle();
        }}
      />
      {label}
    </label>
  );
}

interface SelectFieldProps extends FieldProps {
  readonly options: readonly { readonly value: string; readonly label: string }[];
}

export function SelectField({ label, hint, value, options, onChange }: SelectFieldProps): JSX.Element {
  return (
    <Labelled label={label} hint={hint}>
      {(described) => (
        <select
          {...described}
          value={value}
          onChange={(event) => {
            onChange(event.currentTarget.value);
          }}
        >
          {options.map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
        </select>
      )}
    </Labelled>
  );
}
