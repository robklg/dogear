import type { JSX } from "preact";

import { settingIds, type Logic } from "../logic";
import { fill, messages } from "../messages";
import { Setting } from "./Setting";
import { Button } from "./ui/Button";
import { EndActions } from "./ui/EndActions";
import { Link } from "./ui/Link";
import { Alert } from "./ui/Notice";
import { ScreenFrame } from "./ui/ScreenFrame";

export function AccountScreen({ logic }: { readonly logic: Logic }): JSX.Element {
  const text = messages.value;
  const { signOut, navigation } = logic;
  return (
    <ScreenFrame title={text.accountTitle} back={logic.navigation.back}>
      <p>{fill(text.greeting, { name: signOut.accountName.value ?? "" })}</p>
      {settingIds.map((id) => (
        <Setting key={id} id={id} settings={logic.settings} />
      ))}
      {logic.view.isParent.value ? (
        <Link
          href={navigation.pathOf("household")}
          open={() => {
            navigation.open("household");
          }}
        >
          {text.householdLink}
        </Link>
      ) : null}
      <EndActions>
        <Button press={() => void signOut.signOut()}>{text.signOutAction}</Button>
        <Alert message={signOut.failure.value} />
      </EndActions>
    </ScreenFrame>
  );
}
