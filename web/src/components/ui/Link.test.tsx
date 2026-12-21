import { fireEvent, render, screen } from "@testing-library/preact";
import { expect, test, vi } from "vitest";

import { Icon } from "./Icon";
import { Link } from "./Link";

function clicked(options: MouseEventInit = {}): { opened: boolean; followed: boolean } {
  const open = vi.fn<() => void>();
  render(
    <Link href="/books/find" open={open}>
      Add a book
    </Link>,
  );
  // The browser follows a click that nobody prevented. Prevent it here, after the link had its say.
  let followed = false;
  const watch = (event: Event): void => {
    followed = !event.defaultPrevented;
    event.preventDefault();
  };
  document.addEventListener("click", watch, { once: true });
  fireEvent.click(screen.getByRole("link", { name: "Add a book" }), options);
  return { opened: open.mock.calls.length === 1, followed };
}

test("a plain click shows the screen of the link, and the browser does not load the page", () => {
  expect(clicked()).toEqual({ opened: true, followed: false });
});

test.each([{ ctrlKey: true }, { metaKey: true }, { shiftKey: true }, { altKey: true }, { button: 1 }])(
  "a click that asks for a tab or a window of its own is left to the browser: %o",
  (options) => {
    expect(clicked(options)).toEqual({ opened: false, followed: true });
  },
);

test("a link has its address, and says that it leads to the screen that the person is on", () => {
  render(
    <>
      <Link href="/account" open={() => undefined} current>
        Account
      </Link>
      <Link href="/books/find" open={() => undefined}>
        Add
      </Link>
    </>,
  );

  expect(screen.getByRole("link", { name: "Account" }).getAttribute("href")).toBe("/account");
  expect(screen.getByRole("link", { name: "Account" }).getAttribute("aria-current")).toBe("page");
  expect(screen.getByRole("link", { name: "Add" }).hasAttribute("aria-current")).toBe(false);
});

test("an icon is hidden from assistive technology", () => {
  render(
    <button type="button">
      <Icon name="back" />
      Back
    </button>,
  );

  expect(screen.getByRole("button", { name: "Back" }).querySelector("svg")?.getAttribute("aria-hidden")).toBe("true");
});
