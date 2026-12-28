import { Fragment, type JSX } from "preact";

import { settingIds, type Logic } from "../logic";
import { fill, messages } from "../messages";
import { KeptPhotosNote } from "./KeptPhotosNote";
import { Setting } from "./Setting";
import { Button } from "./ui/Button";
import { EndActions } from "./ui/EndActions";
import { Link } from "./ui/Link";
import { Alert } from "./ui/Notice";
import { ScreenFrame } from "./ui/ScreenFrame";

/** The way to the themes. While the onboarding is open, it stands in the place of that screen. */
function ThemesLink({ logic }: { readonly logic: Logic }): JSX.Element | null {
  const { navigation, onboarding } = logic;
  return onboarding.isOpen.value ? null : (
    <Link
      variant="text"
      href={navigation.pathOf("themes")}
      open={() => {
        navigation.open("themes");
      }}
    >
      {messages.value.themesLink}
    </Link>
  );
}

export function AccountScreen({ logic }: { readonly logic: Logic }): JSX.Element {
  const text = messages.value;
  const { signOut, navigation } = logic;
  return (
    <ScreenFrame title={text.accountTitle} back={logic.navigation.back}>
      <p>{fill(text.greeting, { name: signOut.accountName.value ?? "" })}</p>
      {settingIds.map((id) => (
        <Fragment key={id}>
          <Setting id={id} settings={logic.settings} />
          {id === "theme" ? <ThemesLink logic={logic} /> : null}
        </Fragment>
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
      <KeptPhotosNote days={logic.view.photosKeptDays.value} />
      <EndActions>
        <Button press={() => void signOut.signOut()}>{text.signOutAction}</Button>
        <Alert message={signOut.failure.value} />
      </EndActions>
    </ScreenFrame>
  );
}
