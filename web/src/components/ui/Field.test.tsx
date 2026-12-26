import { render, screen } from "@testing-library/preact";
import { createRef } from "preact";
import { expect, test, vi } from "vitest";

import { choose, enter, valueOf } from "../../test/app";
import { CheckField, SelectField, TextArea, TextField } from "./Field";

test("a check field is found by its label, tells a tap and shows the value that it was given", () => {
  const toggle = vi.fn<() => void>();
  render(<CheckField label="Reading faster" checked={false} onToggle={toggle} />);
  const box = screen.getByRole<HTMLInputElement>("checkbox", { name: "Reading faster" });

  box.click();

  expect(toggle).toHaveBeenCalledOnce();
  // The logic did not take the change, so the box does not show it.
  expect(box.checked).toBe(false);
});

test("a text field is found by its label, shows its value and passes a change on", () => {
  const change = vi.fn<(value: string) => void>();
  render(<TextField label="Title" value="The Fox" onChange={change} />);
  expect(valueOf("Title")).toBe("The Fox");

  enter("Title", "The Fox and the Crow");

  expect(change).toHaveBeenCalledExactlyOnceWith("The Fox and the Crow");
});

test("the hint of a field describes it, and a field without a hint names no description", () => {
  const change = (): void => undefined;
  render(
    <>
      <TextField label="Title" hint="Or the ISBN number." value="" onChange={change} />
      <TextField label="Author" value="" onChange={change} />
      <TextArea label="Summary" hint="Who was in it?" value="" onChange={change} />
      <TextArea label="Notes" value="" onChange={change} />
      <SelectField label="Language" hint="Of the book." value="en" options={[{ value: "en", label: "English" }]} onChange={change} />
      <SelectField label="Locale" value="en" options={[{ value: "en", label: "Dutch" }]} onChange={change} />
    </>,
  );

  expect(screen.getByRole("textbox", { name: "Title", description: "Or the ISBN number." })).toBeDefined();
  expect(screen.getByRole("textbox", { name: "Summary", description: "Who was in it?" })).toBeDefined();
  expect(screen.getByRole("combobox", { name: "Language", description: "Of the book." })).toBeDefined();
  for (const label of ["Author", "Notes", "Locale"]) {
    expect(screen.getByLabelText(label).hasAttribute("aria-describedby")).toBe(false);
  }
});

test("a text field passes on what tells the browser how to help, and its element", () => {
  const element = createRef<HTMLInputElement>();
  render(
    <TextField
      label="Name"
      value=""
      onChange={() => undefined}
      secret
      autocomplete="username"
      inputmode="numeric"
      autocapitalize="none"
      field={element}
    />,
  );
  const field = screen.getByLabelText<HTMLInputElement>("Name");

  expect(element.current).toBe(field);
  expect([field.type, field.autocomplete, field.inputMode]).toEqual(["password", "username", "numeric"]);
  expect(field.getAttribute("autocapitalize")).toBe("none");
});

test("a text area shows its value and passes a change on", () => {
  const change = vi.fn<(value: string) => void>();
  render(<TextArea label="Summary" value="A fox" onChange={change} />);
  expect(valueOf("Summary")).toBe("A fox");

  enter("Summary", "A fox outwits a crow.");

  expect(change).toHaveBeenCalledExactlyOnceWith("A fox outwits a crow.");
});

test("a select field offers its options and passes the chosen value on", () => {
  const change = vi.fn<(value: string) => void>();
  const options = [
    { value: "nl", label: "Dutch" },
    { value: "en", label: "English" },
  ];
  render(<SelectField label="Language" value="en" options={options} onChange={change} />);
  expect(screen.getAllByRole("option").map((option) => option.textContent)).toEqual(["Dutch", "English"]);
  expect(valueOf("Language")).toBe("en");

  choose("Language", "Dutch");

  expect(change).toHaveBeenCalledExactlyOnceWith("nl");
});

test("a hint that comes first stands between the label and the control, and still describes it", () => {
  render(<TextArea label="Summary" hint="Who was in it?" hintFirst value="" onChange={() => undefined} />);
  const control = screen.getByRole("textbox", { description: "Who was in it?" });

  expect(Array.from(control.parentElement?.children ?? []).map((element) => element.tagName)).toEqual([
    "LABEL",
    "P",
    "TEXTAREA",
  ]);
});
