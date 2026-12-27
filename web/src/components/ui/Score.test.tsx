import { render, screen } from "@testing-library/preact";
import { expect, test } from "vitest";

import { scoreOf } from "../../logic";
import { Score } from "./Score";

const earned = scoreOf(
  {
    points: 55,
    parts: [
      { key: "reading", points: 40, limited: true },
      { key: "summary", points: 15 },
    ],
  },
  "en",
);

test("SCREEN-058 a score is one sentence with its figure set apart, each part, and the note on the limit", () => {
  const { container } = render(<Score score={earned} />);

  const region = screen.getByRole("status");
  expect(region.textContent).toBe("You earned 55 dog-ears.");
  expect(Array.from(region.querySelectorAll(".digit")).map((digit) => digit.textContent)).toEqual(["5", "5"]);
  expect(Array.from(container.querySelectorAll("dl > div")).map((part) => part.textContent)).toEqual([
    "reading40",
    "summary15",
  ]);
  expect(container.textContent).toContain("You have all the dog-ears that reading can earn in one day.");
});

test("SCREEN-058 the part of the unknown words names what the reader did, so that its points are not read as a number of words", () => {
  const { container } = render(
    <Score score={scoreOf({ points: 5, parts: [{ key: "unknown_words", points: 5 }] }, "en")} />,
  );

  expect(Array.from(container.querySelectorAll("dl > div")).map((part) => part.textContent)).toEqual([
    "looking for words5",
  ]);
});

test("SCREEN-058 nothing earned is told in words", () => {
  render(<Score score={scoreOf({ points: 0, parts: [{ key: "reading", points: 0 }] }, "en")} />);

  expect(screen.getByRole("status").textContent).toBe("No dog-ears this time.");
});

test("SCREEN-059 without a score it shows nothing", () => {
  const { container } = render(<Score score={null} />);

  expect(container.textContent).toBe("");
});

test("the region is one element while the score arrives, so that it is announced", () => {
  const { rerender } = render(<Score score={null} />);
  const region = screen.getByRole("status");
  expect(region.textContent).toBe("");

  rerender(<Score score={earned} />);

  expect(screen.getAllByRole("status")).toEqual([region]);
});
