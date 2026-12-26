import type { ComponentChildren, JSX } from "preact";

import { settingQuestions, type Logic } from "../logic";
import { fill, messages } from "../messages";
import { Setting } from "./Setting";
import { Button } from "./ui/Button";
import { ScreenFrame, type PrimaryAction } from "./ui/ScreenFrame";

interface OnboardingStepProps {
  readonly question: string;
  readonly number: number;
  readonly count: number;
  /** Greets the reader by this name, on the first step. */
  readonly greet?: string | undefined;
  readonly back?: (() => void) | undefined;
  /** To the next step, or out of the onboarding. */
  readonly action: PrimaryAction;
  /** Leave the onboarding for later: offered while a choice is not saved. */
  readonly later?: (() => void) | undefined;
  /** The setting of the step. */
  readonly children: ComponentChildren;
}

/** One step of the onboarding: a question, its setting and the way on. */
export function OnboardingStep(props: OnboardingStepProps): JSX.Element {
  const { question, greet, back, action } = props;
  return (
    <ScreenFrame title={question} {...(back === undefined ? {} : { back })} primary={action}>
      <Introduction greet={greet} number={props.number} count={props.count} />
      {props.children}
      <FinishLater later={props.later} />
    </ScreenFrame>
  );
}

function Introduction({ greet, number, count }: Pick<OnboardingStepProps, "greet" | "number" | "count">): JSX.Element {
  const text = messages.value;
  return (
    <>
      {greet === undefined ? null : <p>{fill(text.greeting, { name: greet })}</p>}
      <p class="hint">{fill(text.onboardingStep, { number: String(number), count: String(count) })}</p>
    </>
  );
}

function FinishLater({ later }: Pick<OnboardingStepProps, "later">): JSX.Element | null {
  return later === undefined ? null : <Button press={later}>{messages.value.finishLaterAction}</Button>;
}

export function OnboardingScreen({ logic }: { readonly logic: Logic }): JSX.Element {
  const text = messages.value;
  const { onboarding, settings } = logic;
  const id = onboarding.setting.value;
  return (
    // A step of its own for each setting, so that its question takes the focus.
    <OnboardingStep
      key={id}
      question={text[settingQuestions[id]]}
      number={onboarding.number.value}
      count={onboarding.count}
      greet={onboarding.greeting.value}
      back={onboarding.back.value ?? undefined}
      action={{
        label: text[onboarding.actionLabel.value],
        act: onboarding.next,
        waiting: onboarding.waiting.value,
        unavailable: onboarding.unavailable.value,
      }}
      later={onboarding.later.value}
    >
      <Setting id={id} settings={settings} />
    </OnboardingStep>
  );
}
