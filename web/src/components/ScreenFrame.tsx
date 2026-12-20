import { createRef, type ComponentChildren, type JSX } from "preact";
import { useLayoutEffect } from "preact/hooks";

/** The id of the heading of the screen, for what the heading names. */
export const SCREEN_TITLE_ID = "screen-title";

// The app shows one screen at a time, so one heading.
const heading = createRef<HTMLHeadingElement>();

/** Move the focus to the heading of the screen: when what held the focus leaves the page. */
export function focusScreenHeading(): void {
  heading.current?.focus();
}

interface ScreenFrameProps {
  readonly title: string;
  readonly children: ComponentChildren;
}

/**
 * The frame of every screen: the main landmark and the one level-one heading.
 * A screen that appears takes the focus on its heading, so a keyboard and a
 * screen reader continue at the top of it.
 */
export function ScreenFrame({ title, children }: ScreenFrameProps): JSX.Element {
  // Before the browser paints, so the focus never leaves a field that a reader has entered since.
  useLayoutEffect(focusScreenHeading, []);
  return (
    <main>
      <h1 id={SCREEN_TITLE_ID} ref={heading} tabIndex={-1}>
        {title}
      </h1>
      {children}
    </main>
  );
}
