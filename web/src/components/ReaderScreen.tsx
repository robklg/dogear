import type { JSX } from "preact";

import type { Logic } from "../logic";
import { messages } from "../messages";
import { HouseholdNotice } from "./HouseholdScreen";
import { Link } from "./ui/Link";
import { ScreenFrame } from "./ui/ScreenFrame";

/** The way to the settings of a reader. */
export function SettingsLink({ href, open }: { readonly href: string; readonly open: () => void }): JSX.Element {
  return (
    <Link href={href} open={open}>
      {messages.value.readerSettingsLink}
    </Link>
  );
}

/** The screen of the chosen reader. */
export function ReaderScreen({ logic }: { readonly logic: Logic }): JSX.Element {
  const { household, navigation } = logic;
  const reader = household.reader.value;
  return (
    <ScreenFrame title={reader?.name ?? messages.value.roleReader} back={navigation.back}>
      <HouseholdNotice household={household} />
      {reader === null ? null : (
        <SettingsLink
          href={navigation.pathOf("readerSettings")}
          open={() => {
            navigation.open("readerSettings");
          }}
        />
      )}
    </ScreenFrame>
  );
}
