import { createRef, type ComponentChildren, type JSX } from "preact";
import { useId, useLayoutEffect } from "preact/hooks";

import { messages } from "../../messages";
import { Button } from "./Button";
import { Icon } from "./Icon";

// The app shows one screen at a time, so one heading.
const heading = createRef<HTMLHeadingElement>();

/** Move the focus to the heading of the screen: when what held the focus leaves the page. */
export function focusScreenHeading(): void {
  heading.current?.focus();
}

/** The one thing that a person most likely came to the screen to do. */
export interface PrimaryAction {
  readonly label: string;
  /** The accessible name, where the label is not enough without the screen around it. */
  readonly name?: string;
  readonly act: () => void;
  /** An answer is awaited, so the action is not available. */
  readonly waiting?: boolean;
  /** The fields cannot be sent as they are, so the action is not available. */
  readonly unavailable?: boolean;
  /** The action sends the fields of the screen, so the Enter key in a field takes it too. */
  readonly sendsFields?: boolean;
}

interface ScreenFrameProps {
  readonly title: string;
  /** The way back to the screen before this one. The frame shows it at the top. */
  readonly back?: (() => void) | undefined;
  /** Leave the reading session for the books, and finish it later. The frame shows it at the top too. */
  readonly later?: (() => void) | undefined;
  /** Let the timer of the reading session run again. The frame shows it at the top, beside `later`. */
  readonly readOn?: (() => void) | undefined;
  /** The frame shows it at the bottom of the window, where a thumb reaches it. */
  readonly primary?: PrimaryAction | undefined;
  /** What a person should know before the primary action. The frame shows it above that action, always in sight. */
  readonly warning?: ComponentChildren;
  /** The screen keeps this theme whatever the device prefers. */
  readonly theme?: "dark";
  readonly children: ComponentChildren;
}

interface ActionProps extends Pick<ScreenFrameProps, "warning"> {
  readonly action: PrimaryAction;
}

function Action({ action, warning }: ActionProps): JSX.Element {
  return (
    <div class="actions">
      {warning}
      <Button
        variant="primary"
        name={action.name}
        sendsForm={action.sendsFields}
        press={action.sendsFields === true ? undefined : action.act}
        waiting={action.waiting}
        unavailable={action.unavailable}
      >
        {action.label}
      </Button>
    </div>
  );
}

interface WaysProps {
  readonly back: (() => void) | undefined;
  readonly later: (() => void) | undefined;
  readonly readOn: (() => void) | undefined;
}

function Way({ label, press }: { readonly label: string; readonly press: (() => void) | undefined }): JSX.Element | null {
  return press === undefined ? null : (
    <Button variant="text" press={press}>
      {label}
    </Button>
  );
}

/** The ways out of the screen that are not its primary action. */
function Ways({ back, later, readOn }: WaysProps): JSX.Element | null {
  return [back, later, readOn].every((way) => way === undefined) ? null : (
    <div class="ways">
      {back === undefined ? null : (
        <Button variant="text" press={back}>
          <Icon name="back" />
          {messages.value.backAction}
        </Button>
      )}
      <Way label={messages.value.readOnAction} press={readOn} />
      <Way label={messages.value.finishLaterAction} press={later} />
    </div>
  );
}

interface ContentProps extends Pick<ScreenFrameProps, "primary" | "warning" | "children"> {
  readonly titleId: string;
}

function Content({ titleId, primary, warning, children }: ContentProps): JSX.Element {
  if (primary === undefined) {
    return <>{children}</>;
  }
  if (primary.sendsFields !== true) {
    return (
      <>
        {children}
        <Action action={primary} warning={warning} />
      </>
    );
  }
  return (
    <form
      aria-labelledby={titleId}
      onSubmit={(event) => {
        event.preventDefault();
        // The Enter key sends the form also while the button is not available.
        if (primary.unavailable !== true) {
          primary.act();
        }
      }}
    >
      {children}
      <Action action={primary} warning={warning} />
    </form>
  );
}

/**
 * The frame of every screen: the main landmark, the one level-one heading, the
 * way back at the top and the primary action at the bottom. A screen that
 * appears takes the focus on its heading, so a keyboard and a screen reader
 * continue at the top of it.
 */
export function ScreenFrame({
  title,
  back,
  later,
  readOn,
  primary,
  warning,
  theme,
  children,
}: ScreenFrameProps): JSX.Element {
  const titleId = useId();
  // Before the browser paints, so the focus never leaves a field that a reader has entered since.
  useLayoutEffect(focusScreenHeading, []);
  return (
    <main data-theme={theme}>
      <Ways back={back} later={later} readOn={readOn} />
      <h1 id={titleId} ref={heading} tabIndex={-1}>
        {title}
      </h1>
      <Content titleId={titleId} primary={primary} warning={warning}>
        {children}
      </Content>
    </main>
  );
}
