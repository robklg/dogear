import { fireEvent, render, screen } from "@testing-library/preact";
import { expect, test } from "vitest";

import { FileButton } from "./FileButton";

function photo(name: string): File {
  return new File([name], name, { type: "image/jpeg" });
}

function made(multiple = true) {
  const chosen: (readonly File[])[] = [];
  render(
    <>
      <p id="what">A sentence.</p>
      <FileButton
        label="Choose a photo"
        multiple={multiple}
        describedBy="what"
        choose={(files) => chosen.push(files)}
      />
    </>,
  );
  return { chosen, input: screen.getByLabelText<HTMLInputElement>("Choose a photo") };
}

test("SCAN-042 the label names an input for photos, which covers it", () => {
  const { input } = made();

  expect(input.type).toBe("file");
  expect(input.accept).toBe("image/*");
  expect(input.multiple).toBe(true);
  expect(input.hasAttribute("capture")).toBe(false);
  expect(input.getAttribute("aria-describedby")).toBe("what");
  expect(input.closest("label")?.textContent).toBe("Choose a photo");
});

test("SCAN-042 several files arrive together, and the same file can be chosen twice", () => {
  const { chosen, input } = made();
  const files = [photo("one.jpg"), photo("two.jpg")];

  fireEvent.change(input, { target: { files } });
  expect(input.value).toBe("");
  fireEvent.change(input, { target: { files } });

  expect(chosen).toEqual([files, files]);
});

test("SCAN-042 an empty choice does nothing", () => {
  const { chosen, input } = made(false);
  expect(input.multiple).toBe(false);

  fireEvent.change(input, { target: { files: [] } });

  expect(chosen).toEqual([]);
});
