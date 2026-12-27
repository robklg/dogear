// What the other screens say of a challenge: each a quiet line, and nothing where there is none.
import type { JSX } from "preact";

import type { Line, Logic } from "../logic";
import { fill, messages } from "../messages";
import { Button } from "./ui/Button";

/** A sentence about a challenge. */
export function ChallengeNote({ line }: { readonly line: Line | null }): JSX.Element | null {
  return line === null ? null : <p class="hint">{fill(messages.value[line.message], line.values)}</p>;
}

interface ChallengeWayProps {
  readonly line: Line | null;
  readonly open: () => void;
}

/** The way to the challenge, as the books screen shows it (SCREEN-078). */
export function ChallengeWay({ line, open }: ChallengeWayProps): JSX.Element | null {
  return line === null ? null : (
    <Button variant="text" press={open}>
      {fill(messages.value[line.message], line.values)}
    </Button>
  );
}

export function ChallengeOnBooks({ logic }: { readonly logic: Logic }): JSX.Element | null {
  return (
    <ChallengeWay
      line={logic.challenge.booksLine.value}
      open={() => {
        logic.navigation.open("challenge");
      }}
    />
  );
}
