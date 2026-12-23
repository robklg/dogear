import { expect, test } from "vitest";

import { buildOf, withBuild } from "../../service-worker-plugin";

const script = "assets/index-1.js";
const files = new Map([
  ["index.html", "the page"],
  [script, "the app"],
  ["icon.svg", "the icon"],
]);
const worker = "start(DOGEAR_BUILD);";

test("SHELL-003 a build names each of its files once, by its address", () => {
  const { files: named, script: entry } = buildOf(files, script, worker);

  expect(named).toEqual(["/assets/index-1.js", "/icon.svg", "/index.html"]);
  expect(entry).toBe("/assets/index-1.js");
});

test("SHELL-003 a build leaves out the worker of the mock API, which the image does not hold, and itself", () => {
  const more = new Map([...files, ["mockServiceWorker.js", "a mock"], ["sw.js", worker]]);

  expect(buildOf(more, script, worker)).toEqual(buildOf(files, script, worker));
});

test("SHELL-003 a file or a service worker that changed makes another version", () => {
  const { version } = buildOf(files, script, worker);

  expect(buildOf(new Map(files), script, worker).version).toBe(version);
  expect(buildOf(new Map([...files, ["icon.svg", "another icon"]]), script, worker).version).not.toBe(version);
  expect(buildOf(files, script, `${worker} `).version).not.toBe(version);
});

test("SHELL-003 the service worker holds its build, and a build without the place for it fails", () => {
  const build = buildOf(files, script, worker);

  expect(withBuild(worker, build)).toBe(`start(${JSON.stringify(build)});`);
  expect(() => withBuild("start();", build)).toThrow("DOGEAR_BUILD");
});
