import type { JSX } from "preact";

import type { Logic } from "../logic";
import { fill, messages } from "../messages";
import { HouseholdNotice } from "./HouseholdScreen";
import { OverTime } from "./StatisticsScreen";
import { Status } from "./ui/Notice";
import { ScreenFrame } from "./ui/ScreenFrame";

/** The graphs of the chosen reader. */
export function ReaderGraphsScreen({ logic }: { readonly logic: Logic }): JSX.Element {
  const text = messages.value;
  const { household, navigation, readerGraphs } = logic;
  const reader = household.reader.value;
  const shown = readerGraphs.shown.value;
  return (
    <ScreenFrame
      title={reader === null ? text.roleReader : fill(text.readerGraphsTitle, { name: reader.name })}
      back={navigation.back}
    >
      <HouseholdNotice household={household} />
      {reader === null ? null : <Status message={readerGraphs.notice.value} />}
      {shown === null ? null : (
        <OverTime
          shown={shown}
          chooseLanguage={readerGraphs.chooseLanguage}
          chooseAverage={readerGraphs.chooseAverage}
        />
      )}
    </ScreenFrame>
  );
}
