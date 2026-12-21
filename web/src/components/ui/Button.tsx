import type { ComponentChildren, JSX } from "preact";

interface ButtonProps {
  /** What the button says. */
  readonly children: ComponentChildren;
  /** An outline, unless the button is the primary action of the screen or reads as text. */
  readonly variant?: "primary" | "quiet" | "text";
  /** What a press does. A button that sends its form leaves it to the form. */
  readonly press?: (() => void) | undefined;
  /** The button sends the form around it. */
  readonly sendsForm?: boolean | undefined;
  /** An answer is awaited, so the button is not available. It stays in the page and keeps the focus. */
  readonly waiting?: boolean | undefined;
  /** The accessible name, where what the button says is not enough without its surroundings. */
  readonly name?: string;
  /** The id of the element that describes the button. */
  readonly describedBy?: string;
}

export function Button(props: ButtonProps): JSX.Element {
  return (
    <button
      type={props.sendsForm === true ? "submit" : "button"}
      class={props.variant ?? "quiet"}
      aria-label={props.name}
      aria-describedby={props.describedBy}
      aria-disabled={props.waiting}
      onClick={props.press}
    >
      {props.children}
    </button>
  );
}
