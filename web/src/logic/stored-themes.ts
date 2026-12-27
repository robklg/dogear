// The themes that the core server answered last, with the balance of that answer, as the device keeps them for an
// account (DEVICE-022).
import type { KeyValueStorage, OfferedTheme, ThemeList } from "./ports";
import { isRecord, isString } from "./shape";
import { readStored, removeStored, writeStored } from "./stored";

/** Where the browser's storage holds the themes of an account. */
function themesKey(accountId: string): string {
  return `dogear.themes.${accountId}`;
}

function isCount(value: unknown): boolean {
  return typeof value === "number" && Number.isSafeInteger(value) && value >= 0;
}

function isCondition(value: unknown): boolean {
  return isRecord(value) && isString(value["kind"]) && isCount(value["target"]) && isCount(value["reached"]);
}

function isOffered(value: unknown): value is OfferedTheme {
  return (
    isRecord(value) &&
    isString(value["theme"]) &&
    typeof value["owned"] === "boolean" &&
    (value["price"] === undefined || isCount(value["price"])) &&
    (value["condition"] === undefined || isCondition(value["condition"]))
  );
}

function themeListOf(data: unknown): ThemeList | null {
  if (!isRecord(data)) {
    return null;
  }
  const points = data["points"];
  const themes = data["themes"];
  return isCount(points) && Array.isArray(themes) && themes.every(isOffered)
    ? { points: points as number, themes }
    : null;
}

/** What is kept, or null when the device holds no themes for the account. */
export function storedThemes(storage: KeyValueStorage, accountId: string): ThemeList | null {
  return readStored(storage, themesKey(accountId), "themes", themeListOf);
}

export function keepThemes(storage: KeyValueStorage, accountId: string, list: ThemeList): void {
  writeStored(storage, themesKey(accountId), list);
}

export function forgetThemes(storage: KeyValueStorage, accountId: string): void {
  removeStored(storage, themesKey(accountId));
}
