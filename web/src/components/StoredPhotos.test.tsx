// The photos of pages across a reload, and the button that sends what waits.
import { fireEvent, screen, waitFor } from "@testing-library/preact";
import { expect, test } from "vitest";

import { deviceOfBookworm, heading, press, said, type Device, type OpenApp } from "../test/app";
import { pagePhoto } from "../test/fakes";

/** A device on which bookworm read and stopped, so the app asks for the pages. */
async function deviceAtThePages(): Promise<Device & OpenApp> {
  const made = await deviceOfBookworm();
  press("Start reading The Fox and the Crow");
  await heading("You are reading");
  press("Stop reading");
  await heading("Show your pages");
  return made;
}

async function choosePhoto(): Promise<void> {
  const input = await screen.findByLabelText("Choose a photo");
  fireEvent.change(input, { target: { files: [pagePhoto()] } });
}

function photos(): (string | null)[] {
  const list = screen.getByRole("list", { name: "Your photos" });
  return Array.from(list.querySelectorAll("button"), (button) => button.getAttribute("aria-label"));
}

const sendNow = "Send now";
const unread = "Some pages are not read yet.";

test("DEVICE-005 a photo is still there after a reload", async () => {
  const { close, open } = await deviceAtThePages();
  await choosePhoto();
  await waitFor(() => {
    expect(photos()).toEqual(["Photo 1: Page 12. 11 words."]);
  });
  close();

  await open();

  await waitFor(() => {
    expect(photos()).toEqual(["Photo 1: Page 12. 11 words."]);
  });
});

test("DEVICE-008 a photo that was not sent is sent when the app starts again", async () => {
  const { server, close, open } = await deviceAtThePages();
  server.goDown();
  await choosePhoto();
  await waitFor(() => {
    expect(photos()).toEqual(["Photo 1: not sent yet."]);
  });
  close();
  server.comeUp();

  await open();

  await waitFor(() => {
    expect(photos()).toEqual(["Photo 1: Page 12. 11 words."]);
  });
  // The request of the outage and the one after it, under one identifier.
  expect(server.scans).toHaveLength(2);
  expect(new Set(server.scans.map(({ scanId }) => scanId)).size).toBe(1);
});

test("SCREEN-025 the reader can send what waits now", async () => {
  const { server } = await deviceAtThePages();
  expect(screen.queryByRole("button", { name: sendNow })).toBeNull();
  server.goDown();
  await choosePhoto();
  await screen.findByRole("button", { name: sendNow });
  server.comeUp();

  press(sendNow);

  await waitFor(() => {
    expect(photos()).toEqual(["Photo 1: Page 12. 11 words."]);
  });
  expect(screen.queryByRole("button", { name: sendNow })).toBeNull();
});

test("SCREEN-025 away from the photos, the app says that pages are not read yet", async () => {
  const { server } = await deviceAtThePages();
  server.goDown();
  await choosePhoto();
  await screen.findByRole("button", { name: sendNow });
  expect(said().statuses).not.toContain(unread);

  press("Done");
  await heading("What did you read?");
  expect(said().statuses).toContain(unread);

  server.comeUp();
  press(sendNow);
  await waitFor(() => {
    expect(said().statuses).not.toContain(unread);
  });
});

test("SCREEN-025 a write that waits can be sent now, and the focus stays on the screen", async () => {
  const { server } = await deviceOfBookworm();
  server.goDown();
  press("Start reading The Fox and the Crow");
  await heading("You are reading");
  const button = await screen.findByRole("button", { name: sendNow });
  server.comeUp();

  button.focus();
  fireEvent.click(button);

  await waitFor(() => {
    expect(screen.queryByRole("button", { name: sendNow })).toBeNull();
  });
  expect(document.activeElement).toBe(screen.getByRole("heading", { level: 1 }));
});

test("SCAN-017 after a reload the summary screen shows the count of the core server", async () => {
  const { server, close, open, forgetPhotos } = await deviceAtThePages();
  await choosePhoto();
  await waitFor(() => {
    expect(said().statuses).toContain("11 new words so far.");
  });
  press("Done");
  await heading("What did you read?");
  close();
  forgetPhotos();

  await open();

  await waitFor(() => {
    expect(screen.getByRole("main").textContent).toContain("You read 1 page");
  });
  expect(server.scans).toHaveLength(1);
});

test("SCAN-017 the words that the core server counts show although the device lost the photos", async () => {
  const { close, open, forgetPhotos } = await deviceAtThePages();
  await choosePhoto();
  await waitFor(() => {
    expect(said().statuses).toContain("11 new words so far.");
  });
  close();
  forgetPhotos();

  await open();

  await waitFor(() => {
    expect(said().statuses).toContain("11 new words so far.");
  });
  expect(screen.getByRole("button", { name: "Done" })).toBeDefined();
});
