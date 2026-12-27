// The further themes of the signed-in account: what each takes, and buying one. The core server derives them from
// every reading session, so they are asked for only where they show.
import { computed, signal, type ReadonlySignal } from "@preact/signals";

import { locale, messages, type MessageKey } from "../messages";
import { numberAsFigure } from "./format";
import { rejectionMessage } from "./message-keys";
import type { KeyValueStorage, OfferedTheme, Scheduler, ThemeApi, ThemeList } from "./ports";
import type { Line } from "./progress";
import { createRead } from "./read";
import type { Reading } from "./reading";
import { forgetThemes, keepThemes, storedThemes } from "./stored-themes";
import type { ThemeEditor } from "./theme-editor";
import { freeThemes, isTheme, labelOfTheme, type Theme } from "./themes";

export type ThemeState = "forSale" | "tooDear" | "toEarn" | "owned" | "chosen";

export interface ThemeCard {
  readonly theme: Theme;
  readonly name: string;
  readonly state: ThemeState;
  /** What the card says: the price, what earns the theme or that it is owned. */
  readonly line: Line;
  /** The question whether to buy it, while it stands, or null. */
  readonly question: Line | null;
}

// The functions are properties, so a component can pass one on as a handler.
export interface ThemeShop {
  /** The balance in a sentence, also at zero, or null while it is unknown. */
  readonly points: ReadonlySignal<Line | null>;
  /** Each further theme that the app knows, in the order of the list. */
  readonly cards: ReadonlySignal<readonly ThemeCard[]>;
  /** The further themes that the account owns, as far as the device knows. */
  readonly owned: ReadonlySignal<readonly Theme[]>;
  /** Whether a purchase waits for its answer. */
  readonly sending: ReadonlySignal<boolean>;
  /** What became of the last purchase, or why there is no list, or null. */
  readonly notice: ReadonlySignal<Line | null>;
  /** Ask whether to buy the theme. */
  readonly ask: (theme: Theme) => void;
  readonly cancel: () => void;
  /** Buy the theme that was asked about. */
  readonly buy: () => Promise<void>;
  /** Choose a theme that the account owns. */
  readonly use: (theme: Theme) => Promise<void>;
  /** Ask the core server again. */
  readonly refresh: () => Promise<void>;
  /** Ask once more: when the network returns. */
  readonly wake: () => Promise<void>;
}

export interface ThemeShopPorts {
  readonly api: ThemeApi;
  readonly storage: KeyValueStorage;
  readonly scheduler: Scheduler;
  readonly reading: Pick<Reading, "accountId">;
  /** The screen that shows something of the themes, or null. */
  readonly shown: ReadonlySignal<"account" | "onboarding" | "themes" | null>;
  /** The theme that the core server holds for the account, or null. */
  readonly chosen: ReadonlySignal<string | null>;
  /** The editor of the chosen theme. */
  readonly editor: Pick<ThemeEditor, "choose" | "failure" | "clearFailure">;
  /** Whether the core server confirmed the sign-in of the account whose record the device shows. */
  readonly maySend: ReadonlySignal<boolean>;
  readonly signedOut: ReadonlySignal<boolean>;
  /** Whether the core server has left the question who is signed in unanswered. */
  readonly unanswered: ReadonlySignal<boolean>;
  readonly onNotSignedIn: () => void;
  /** Called with the balance that the answer to a purchase tells. */
  readonly onBalance: (points: number) => void;
}

/** What became of the last purchase. */
type Outcome =
  | { readonly kind: "bought"; readonly theme: Theme }
  /** No answer came: the core server may have stored it. */
  | { readonly kind: "unknown"; readonly theme: Theme }
  | { readonly kind: "failed"; readonly message: MessageKey };

const CONDITIONS: Readonly<Record<string, { readonly one: MessageKey; readonly many: MessageKey }>> = {
  streak_days: { one: "themeEarnStreakOne", many: "themeEarnStreak" },
  finished_books: { one: "themeEarnBooks", many: "themeEarnBooks" },
  met_challenges: { one: "themeEarnChallenges", many: "themeEarnChallenges" },
};

const line = (message: MessageKey, values: Readonly<Record<string, string>> = {}): Line => ({ message, values });

function nameOf(theme: Theme): string {
  return messages.value[labelOfTheme(theme)];
}

function figure(value: number): string {
  return numberAsFigure(value, locale.value);
}

type Told = Pick<ThemeCard, "state" | "line">;

/** What the card of a theme that is not owned says: its price or what earns it. Null where the app cannot say it. */
function toGet({ price, condition }: OfferedTheme, points: number): Told | null {
  if (condition !== undefined) {
    const known = CONDITIONS[condition.kind];
    return known === undefined
      ? null
      : {
          state: "toEarn",
          line: line(condition.reached === 1 ? known.one : known.many, {
            target: figure(condition.target),
            reached: figure(condition.reached),
          }),
        };
  }
  if (price === undefined) {
    return null;
  }
  return points >= price
    ? { state: "forSale", line: line("themePrice", { price: figure(price) }) }
    : { state: "tooDear", line: line("themeTooDear", { price: figure(price), more: figure(price - points) }) };
}

function toldOf(offered: OfferedTheme, points: number, isChosen: boolean): Told | null {
  if (isChosen) {
    return { state: "chosen", line: line("themeChosen") };
  }
  return offered.owned ? { state: "owned", line: line("themeOwned") } : toGet(offered, points);
}

export function createThemeShop(ports: ThemeShopPorts): ThemeShop {
  const { api, storage, reading, editor, signedOut } = ports;
  const asked = signal<Theme | null>(null);
  const sending = signal(false);
  const outcome = signal<Outcome | null>(null);
  // Counts the visits that ended: an answer to a purchase of an earlier visit is not told.
  let visits = 0;

  const read = createRead<string, ThemeList>({
    scheduler: ports.scheduler,
    key: reading.accountId,
    maySend: computed(() => ports.maySend.value && ports.shown.value !== null),
    request: async () => api.listThemes(),
    onNotSignedIn: ports.onNotSignedIn,
    kept: {
      read: (account) => storedThemes(storage, account),
      write: (account, list) => {
        // An answer that comes after the sign-out puts nothing back on the device.
        if (!signedOut.peek()) {
          keepThemes(storage, account, list);
        }
      },
    },
  });

  function leave(): void {
    visits += 1;
    asked.value = null;
    outcome.value = null;
    editor.clearFailure();
  }

  // As the balance: from one screen that shows the themes directly to another, the read stays on and asks here.
  let shownBefore = ports.shown.peek();
  ports.shown.subscribe((shown) => {
    const before = shownBefore;
    shownBefore = shown;
    if (before === "themes" && shown !== "themes") {
      leave();
    } else if (shown === "themes" && before !== "themes") {
      editor.clearFailure();
    }
    if (before !== null && shown !== null && before !== shown) {
      void read.refresh();
    }
  });

  // A sign-out takes it off the device.
  let owner = reading.accountId.peek();
  reading.accountId.subscribe((accountId) => {
    owner = accountId ?? owner;
  });
  signedOut.subscribe((out) => {
    if (out && owner !== null) {
      forgetThemes(storage, owner);
    }
  });

  /** The offered theme as the list holds it, or undefined. */
  function offered(theme: Theme): OfferedTheme | undefined {
    return read.value.peek()?.themes.find((entry) => entry.theme === theme);
  }

  function isAffordable(theme: Theme): number | null {
    const price = offered(theme)?.price;
    const points = read.value.peek()?.points ?? 0;
    return offered(theme)?.owned === false && price !== undefined && points >= price ? price : null;
  }

  async function send(theme: Theme, price: number): Promise<void> {
    const account = reading.accountId.peek();
    const visit = visits;
    sending.value = true;
    const answer = await api.buyTheme(theme, price);
    sending.value = false;
    // Another account is signed in now: the answer is not for this list.
    if (account !== reading.accountId.peek()) {
      return;
    }
    const tell = (next: Outcome): void => {
      if (visit === visits) {
        outcome.value = next;
      }
    };
    switch (answer.kind) {
      case "confirmed":
        read.update(() => answer.data);
        ports.onBalance(answer.data.points);
        tell({ kind: "bought", theme });
        return;
      case "notSignedIn":
        ports.onNotSignedIn();
        break;
      case "rejected":
        // Owned already is the news that it is owned: the list shows it, without an error.
        if (answer.code !== "theme_owned") {
          tell({ kind: "failed", message: rejectionMessage[answer.code] });
        }
        break;
      case "unreachable":
      case "failed":
        tell({ kind: "unknown", theme });
        break;
    }
    await read.refresh();
  }

  const owned = computed(() =>
    (read.value.value?.themes ?? []).flatMap(({ theme, owned: isOwned }) =>
      isOwned && isTheme(theme) ? [theme] : [],
    ),
  );

  return {
    points: computed(() => {
      const points = read.value.value?.points;
      if (points === undefined) {
        return null;
      }
      return points === 0
        ? line("themesNoPoints")
        : line(points === 1 ? "balanceOne" : "balanceMany", { count: figure(points) });
    }),
    cards: computed(() => {
      const list = read.value.value;
      return (list?.themes ?? []).flatMap((entry) => {
        const { theme } = entry;
        if (list === null || !isTheme(theme) || freeThemes.includes(theme)) {
          return [];
        }
        // A theme with a condition that the app does not know is left out, also where it is owned.
        if (entry.condition !== undefined && CONDITIONS[entry.condition.kind] === undefined) {
          return [];
        }
        const told = toldOf(entry, list.points, ports.chosen.value === theme);
        if (told === null) {
          return [];
        }
        const { price } = entry;
        const question =
          asked.value === theme && told.state === "forSale" && price !== undefined
            ? line("themeBuyQuestion", {
                name: nameOf(theme),
                price: figure(price),
                rest: figure(list.points - price),
              })
            : null;
        return [{ theme, name: nameOf(theme), question, ...told }];
      });
    }),
    owned,
    sending,
    notice: computed(() => {
      const last = outcome.value;
      if (last === null) {
        if (ports.unanswered.value || read.state.value.kind === "unreachable") {
          return line("serverUnreachable");
        }
        return read.value.value === null && read.state.value.kind === "loading" ? line("themesAwaited") : null;
      }
      if (last.kind === "failed") {
        return line(last.message);
      }
      // A purchase whose answer was lost shows as owned at the next one.
      const isBought = last.kind === "bought" || owned.value.includes(last.theme);
      return isBought ? line("themeBought", { name: nameOf(last.theme) }) : line("themeBuyUnknown");
    }),
    ask: (theme) => {
      if (!sending.peek() && isAffordable(theme) !== null) {
        outcome.value = null;
        asked.value = theme;
      }
    },
    cancel: () => {
      asked.value = null;
    },
    buy: async () => {
      const theme = asked.peek();
      const price = theme === null ? null : isAffordable(theme);
      asked.value = null;
      if (theme === null || price === null || sending.peek()) {
        return;
      }
      if (!ports.maySend.peek()) {
        outcome.value = { kind: "failed", message: "tryAgainLater" };
        return;
      }
      await send(theme, price);
    },
    use: async (theme) => {
      await editor.choose(theme);
      // A refusal tells that the list is behind.
      if (editor.failure.peek() !== null) {
        await read.refresh();
      }
    },
    refresh: async () => read.refresh(),
    wake: async () => (read.state.peek().kind === "loaded" ? read.refresh() : read.wake()),
  };
}
