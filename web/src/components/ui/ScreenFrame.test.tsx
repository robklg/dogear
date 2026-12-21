import { render, screen } from "@testing-library/preact";
import { expect, test, vi } from "vitest";

import { press, submitIsHandled } from "../../test/app";
import { ScreenFrame } from "./ScreenFrame";

test("the primary action of a screen is a button with its label, and a press acts once", () => {
  const act = vi.fn<() => void>();
  render(
    <ScreenFrame title="You are reading" primary={{ label: "Stop reading", act }}>
      <p>The Fox and the Crow</p>
    </ScreenFrame>,
  );
  expect(screen.queryByRole("form")).toBeNull();

  press("Stop reading");

  expect(act).toHaveBeenCalledOnce();
});

test("a primary action that sends the fields makes the screen a form with the name of its title", () => {
  const act = vi.fn<() => void>();
  render(
    <ScreenFrame title="What did you read?" primary={{ label: "Hand in", act, sendsFields: true }}>
      <input aria-label="Summary" />
    </ScreenFrame>,
  );
  const form = screen.getByRole("form", { name: "What did you read?" });
  expect(form.contains(screen.getByLabelText("Summary"))).toBe(true);

  // The browser submits the form when a person takes the Enter key in a field.
  expect(submitIsHandled("What did you read?")).toBe(true);
  expect(act).toHaveBeenCalledOnce();
  press("Hand in");
  expect(act).toHaveBeenCalledTimes(2);
});

test("a primary action that waits says that it is not available", () => {
  render(
    <ScreenFrame title="Sign in" primary={{ label: "Signing in…", act: () => undefined, waiting: true }}>
      {null}
    </ScreenFrame>,
  );

  expect(screen.getByRole("button", { name: "Signing in…" }).getAttribute("aria-disabled")).toBe("true");
});

test("a screen with a way back has a button that takes it", () => {
  const back = vi.fn<() => void>();
  render(
    <ScreenFrame title="Find a book" back={back}>
      {null}
    </ScreenFrame>,
  );

  press("Back");

  expect(back).toHaveBeenCalledOnce();
});

test("a screen without a way back and without a primary action has no button of its own", () => {
  render(
    <ScreenFrame title="Just a moment">
      <p>Connecting…</p>
    </ScreenFrame>,
  );

  expect(screen.queryAllByRole("button")).toEqual([]);
});

test("a screen in the dark theme says so on its main landmark, and a screen without a theme says nothing", () => {
  const { rerender } = render(<ScreenFrame title="You are reading">{null}</ScreenFrame>);
  expect(screen.getByRole("main").hasAttribute("data-theme")).toBe(false);

  rerender(
    <ScreenFrame title="You are reading" theme="dark">
      {null}
    </ScreenFrame>,
  );

  expect(screen.getByRole("main").getAttribute("data-theme")).toBe("dark");
});
