import { readFileSync, existsSync } from "node:fs";
import { expect, test } from "vitest";

const here = (path: string): URL => new URL(path, import.meta.url);
const page = readFileSync(here("../index.html"), "utf8");
const manifest = JSON.parse(readFileSync(here("../public/manifest.webmanifest"), "utf8")) as {
  readonly name: string;
  readonly short_name: string;
  readonly start_url: string;
  readonly scope: string;
  readonly display: string;
  readonly theme_color: string;
  readonly background_color: string;
  readonly icons: readonly { readonly src: string; readonly sizes: string; readonly type: string; readonly purpose?: string }[];
};
const stylesheet = readFileSync(here("./app.css"), "utf8");

/** The width and height that the header of a PNG file states. */
function pngSize(file: URL): string {
  const bytes = readFileSync(file);
  return `${String(bytes.readUInt32BE(16))}x${String(bytes.readUInt32BE(20))}`;
}

/** The light and the dark value of the paper. */
function paper(): readonly [string, string] {
  const match = /--paper:\s*light-dark\((#[0-9a-f]{6}),\s*(#[0-9a-f]{6})\)/i.exec(stylesheet);
  return [match?.[1] ?? "", match?.[2] ?? ""];
}

test("SHELL-001 the app shell links the manifest, the icons and the colours of the paper", () => {
  const [light, dark] = paper();

  expect(page).toContain('<link rel="manifest" href="/manifest.webmanifest"');
  expect(page).toContain('<link rel="icon" href="/icon.svg"');
  expect(page).toContain('<link rel="apple-touch-icon" href="/apple-touch-icon.png"');
  expect(page).toContain(`<meta name="theme-color" content="${light}" media="(prefers-color-scheme: light)"`);
  expect(page).toContain(`<meta name="theme-color" content="${dark}" media="(prefers-color-scheme: dark)"`);
  expect(light).toBe("#fdfcf8");
});

test("SHELL-001 the manifest opens the app as a standalone app at its start", () => {
  expect(manifest.name).toBe("Dogear");
  expect(manifest.short_name).toBe("Dogear");
  expect(manifest.start_url).toBe("/");
  expect(manifest.scope).toBe("/");
  expect(manifest.display).toBe("standalone");
  expect(manifest.theme_color).toBe(paper()[0]);
  expect(manifest.background_color).toBe(paper()[0]);
});

test("SHELL-001 the manifest names icons of the sizes that a device needs, and one that can be masked", () => {
  const raster = manifest.icons.filter((icon) => icon.type === "image/png");

  expect(raster.map((icon) => `${icon.sizes}:${icon.purpose ?? "any"}`).sort()).toEqual(["192x192:any", "512x512:any", "512x512:maskable"]);
  for (const icon of raster) {
    const file = here(`../public${icon.src}`);
    expect(existsSync(file), icon.src).toBe(true);
    expect(pngSize(file), icon.src).toBe(icon.sizes);
  }
  expect(manifest.icons.some((icon) => icon.type === "image/svg+xml" && existsSync(here(`../public${icon.src}`)))).toBe(true);
  expect(pngSize(here("../public/apple-touch-icon.png"))).toBe("180x180");
});
