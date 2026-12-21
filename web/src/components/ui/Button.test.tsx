import { render, screen } from "@testing-library/preact";
import { expect, test, vi } from "vitest";

import { press } from "../../test/app";
import { Button } from "./Button";

test.each(["primary", "quiet", "text"] as const)("a button of the variant %s is found by its label and acts on a press", (variant) => {
  const act = vi.fn<() => void>();
  render(
    <Button variant={variant} press={act}>
      Find book
    </Button>,
  );

  press("Find book");

  expect(act).toHaveBeenCalledOnce();
});

test("a button that waits says that it is not available, and one that can wait says that it is", () => {
  render(
    <>
      <Button waiting>Finding the book…</Button>
      <Button waiting={false}>Find book</Button>
      <Button>Choose</Button>
    </>,
  );
  const availability = (name: string): string | null =>
    screen.getByRole("button", { name }).getAttribute("aria-disabled");

  expect(availability("Finding the book…")).toBe("true");
  expect(availability("Find book")).toBe("false");
  expect(availability("Choose")).toBeNull();
});

test("a button passes on an accessible name and a description", () => {
  render(
    <>
      <p id="reason">The book is unknown.</p>
      <Button name="Choose The Fox and the Crow" describedBy="reason">
        Choose
      </Button>
    </>,
  );

  expect(
    screen.getByRole("button", { name: "Choose The Fox and the Crow", description: "The book is unknown." }),
  ).toBeDefined();
});

test("a button sends the form around it only when it says so", () => {
  const send = vi.fn<(event: Event) => void>((event) => {
    event.preventDefault();
  });
  render(
    <form onSubmit={send}>
      <Button>Choose</Button>
      <Button sendsForm>Find book</Button>
    </form>,
  );

  press("Choose");
  expect(send).not.toHaveBeenCalled();
  press("Find book");
  expect(send).toHaveBeenCalledOnce();
});
