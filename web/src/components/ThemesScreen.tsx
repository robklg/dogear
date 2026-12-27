import type { JSX } from "preact";
import { useId } from "preact/hooks";

import type { Line, Logic, Theme, ThemeCard } from "../logic";
import { fill, messages, type MessageKey } from "../messages";
import { AskFirst } from "./AskFirst";
import { Button } from "./ui/Button";
import { Mark } from "./ui/Mark";
import { Alert, Status } from "./ui/Notice";
import { ScreenFrame } from "./ui/ScreenFrame";

/** What a person can do on the screen. */
export interface ThemeActions {
  readonly back: () => void;
  readonly ask: (theme: Theme) => void;
  readonly cancel: () => void;
  readonly buy: () => void;
  readonly use: (theme: Theme) => void;
}

interface FrameProps {
  /** The balance in a sentence, or null while it is unknown. */
  readonly points: Line | null;
  readonly cards: readonly ThemeCard[];
  /** Whether a purchase waits for its answer. */
  readonly sending: boolean;
  /** Whether a choice of a theme waits for its answer. */
  readonly choosing: boolean;
  readonly notice: Line | null;
  /** Why the last choice of a theme was not made, or null. */
  readonly failure: MessageKey | null;
  readonly actions: ThemeActions;
  /** The level of the name of a theme. */
  readonly heading?: "h2" | "h3";
}

type CardProps = Pick<FrameProps, "sending" | "choosing" | "actions" | "heading"> & { readonly card: ThemeCard };

function CardAction({ card, sending, choosing, actions }: CardProps): JSX.Element | null {
  const text = messages.value;
  if (card.state === "owned") {
    return (
      <Button
        name={fill(text.themeUseName, { name: card.name })}
        waiting={choosing}
        press={() => {
          actions.use(card.theme);
        }}
      >
        {text.themeUseAction}
      </Button>
    );
  }
  return card.state !== "forSale" ? null : (
    <AskFirst
      label={text.themeBuyAction}
      name={fill(text.themeBuyName, { name: card.name })}
      waiting={sending}
      asked={card.question !== null}
      ask={() => {
        actions.ask(card.theme);
      }}
      warning={card.question === null ? "" : fill(text[card.question.message], card.question.values)}
      confirmLabel={text.themeBuyConfirm}
      cancelLabel={text.themeBuyCancel}
      confirm={actions.buy}
      cancel={actions.cancel}
    />
  );
}

/** A theme in its own colours, so the card is what the theme looks like. */
function Card(props: CardProps): JSX.Element {
  const { card, heading: Heading = "h2" } = props;
  const text = messages.value;
  const id = useId();
  return (
    <article class="theme-card" data-theme={card.theme} aria-labelledby={id}>
      <Heading id={id} class="theme-name">
        <Mark />
        {card.name}
      </Heading>
      <p class="theme-sample">{text.themeSample}</p>
      <p>{fill(text[card.line.message], card.line.values)}</p>
      <CardAction {...props} />
    </article>
  );
}

/** A sentence that shows once it is known. */
function Told({ line }: { readonly line: Line | null }): JSX.Element | null {
  return line === null ? null : <p>{fill(messages.value[line.message], line.values)}</p>;
}

/** The live region of what became of the last purchase, or why there is no list. */
function Notice({ line }: { readonly line: Line | null }): JSX.Element {
  const { message, values } = line ?? { message: null, values: {} };
  return <Status message={message} values={values} />;
}

/** The themes screen in one of its states. */
export function ThemesFrame({ points, notice, failure, cards, heading = "h2", ...props }: FrameProps): JSX.Element {
  return (
    <ScreenFrame title={messages.value.themesTitle} back={props.actions.back}>
      <Told line={points} />
      <Notice line={notice} />
      <Alert message={failure} />
      {cards.map((card) => (
        <Card key={card.theme} card={card} heading={heading} {...props} />
      ))}
    </ScreenFrame>
  );
}

export function ThemesScreen({ logic }: { readonly logic: Logic }): JSX.Element {
  const { themeShop, settings, navigation } = logic;
  return (
    <ThemesFrame
      points={themeShop.points.value}
      cards={themeShop.cards.value}
      sending={themeShop.sending.value}
      choosing={settings.theme.pending.value}
      notice={themeShop.notice.value}
      failure={settings.theme.failure.value}
      actions={{
        back: navigation.back,
        ask: themeShop.ask,
        cancel: themeShop.cancel,
        buy: () => void themeShop.buy(),
        use: (theme) => void themeShop.use(theme),
      }}
    />
  );
}
