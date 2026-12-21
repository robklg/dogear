import type { JSX } from "preact";

import type { Logic } from "../logic";
import { fill, messages } from "../messages";
import { Button } from "./ui/Button";
import { Alert } from "./ui/Notice";
import { ScreenFrame } from "./ui/ScreenFrame";

export function AccountScreen({ logic }: { readonly logic: Logic }): JSX.Element {
  const text = messages.value;
  const { signOut } = logic;
  return (
    <ScreenFrame title={text.accountTitle} back={logic.navigation.back}>
      <p>{fill(text.greeting, { name: signOut.accountName.value ?? "" })}</p>
      <Button press={() => void signOut.signOut()}>{text.signOutAction}</Button>
      <Alert message={signOut.failure.value} />
    </ScreenFrame>
  );
}
