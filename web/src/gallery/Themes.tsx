// The themes screen in each of its states, and the setting of an account that owns a theme.
import { signal } from "@preact/signals";
import type { JSX } from "preact";

import { Theme } from "../components/Theme";
import { ThemesFrame, type ThemeActions } from "../components/ThemesScreen";
import type { Line, ThemeCard, ThemeEditor, ThemeState } from "../logic";

const nothing = (): void => undefined;
const actions: ThemeActions = { back: nothing, ask: nothing, cancel: nothing, buy: nothing, use: nothing };

const owning: ThemeEditor = {
  chosen: signal("meadow"),
  options: signal(["light", "dark", "meadow", "campfire"] as const),
  pending: signal(false),
  failure: signal(null),
  clearFailure: nothing,
  choose: async () => Promise.resolve(),
};

const balance = (count: string): Line => ({ message: "balanceMany", values: { count } });

function card(theme: ThemeCard["theme"], name: string, state: ThemeState, line: Line): ThemeCard {
  return { theme, name, state, line, question: null };
}

const tooDear = (price: string, more: string): Line => ({ message: "themeTooDear", values: { price, more } });
const forSale = (price: string): Line => ({ message: "themePrice", values: { price } });
const toEarn = (message: Line["message"], target: string, reached: string): Line => ({
  message,
  values: { target, reached },
});

function earned(streak: string, books: string, challenges: string): readonly ThemeCard[] {
  return [
    card("campfire", "Campfire", "toEarn", toEarn("themeEarnStreak", "30", streak)),
    card("treasure_map", "Treasure map", "toEarn", toEarn("themeEarnBooks", "5", books)),
    card("northern_lights", "Northern lights", "toEarn", toEarn("themeEarnChallenges", "5", challenges)),
  ];
}

const nothingOwned: readonly ThemeCard[] = [
  card("meadow", "Meadow", "tooDear", tooDear("700", "460")),
  card("deep_sea", "Deep sea", "tooDear", tooDear("1400", "1160")),
  card("strawberry", "Strawberry", "tooDear", tooDear("2100", "1860")),
  ...earned("0", "0", "0"),
];

const asked: readonly ThemeCard[] = [
  {
    ...card("meadow", "Meadow", "forSale", forSale("700")),
    question: { message: "themeBuyQuestion", values: { name: "Meadow", price: "700", rest: "40" } },
  },
  card("deep_sea", "Deep sea", "tooDear", tooDear("1400", "660")),
];

const halfway: readonly ThemeCard[] = [
  card("meadow", "Meadow", "chosen", { message: "themeChosen", values: {} }),
  card("deep_sea", "Deep sea", "owned", { message: "themeOwned", values: {} }),
  card("strawberry", "Strawberry", "forSale", forSale("2100")),
  ...earned("12", "3", "2"),
];

interface SampleProps {
  readonly points: Line | null;
  readonly cards: readonly ThemeCard[];
  readonly notice?: Line;
}

function Sample({ points, cards, notice }: SampleProps): JSX.Element {
  return (
    <div class="window">
      <ThemesFrame
        points={points}
        cards={cards}
        sending={false}
        choosing={false}
        notice={notice ?? null}
        failure={null}
        actions={actions}
        heading="h3"
      />
    </div>
  );
}

export function ThemeSamples(): JSX.Element {
  return (
    <>
      <Theme editor={owning} />
      <Sample points={balance("240")} cards={nothingOwned} />
      <Sample points={balance("740")} cards={asked} />
      <Sample points={balance("2300")} cards={halfway} />
      <Sample points={null} cards={[]} notice={{ message: "serverUnreachable", values: {} }} />
    </>
  );
}
