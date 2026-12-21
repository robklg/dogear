// The fields of a form: each has a label, and may have a hint that describes it.
import type { ComponentChildren, InputHTMLAttributes, JSX, Ref } from "preact";
import { useId } from "preact/hooks";

interface FieldProps {
  readonly label: string;
  readonly hint?: string | undefined;
  readonly value: string;
  readonly onChange: (value: string) => void;
}

/** What the element of a field takes from its label and its hint. */
interface Described {
  readonly id: string;
  readonly "aria-describedby": string | undefined;
}

interface LabelledProps extends Pick<FieldProps, "label" | "hint"> {
  readonly children: (described: Described) => ComponentChildren;
}

function Labelled({ label, hint, children }: LabelledProps): JSX.Element {
  const id = useId();
  const hintId = `${id}-hint`;
  return (
    <div class="field">
      <label for={id}>{label}</label>
      {children({ id, "aria-describedby": hint === undefined ? undefined : hintId })}
      {hint === undefined ? null : (
        <p id={hintId} class="hint">
          {hint}
        </p>
      )}
    </div>
  );
}

type InputAttributes = Pick<
  InputHTMLAttributes,
  "autocomplete" | "inputmode" | "autocapitalize" | "spellcheck"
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

const VISIBLE_ROWS = 8;

/** A field for a text of several lines. */
export function TextArea({ label, hint, value, onChange }: FieldProps): JSX.Element {
  return (
    <Labelled label={label} hint={hint}>
      {(described) => (
        <textarea
          {...described}
          rows={VISIBLE_ROWS}
          value={value}
          onInput={(event) => {
            onChange(event.currentTarget.value);
          }}
        />
      )}
    </Labelled>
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
