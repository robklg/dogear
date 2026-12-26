import type { JSX } from "preact";
import { useId } from "preact/hooks";

import type { Logic, Member } from "../logic";
import { fill, messages } from "../messages";
import { AppLanguage } from "./AppLanguage";
import { BookLanguages } from "./BookLanguages";
import { Alert, Status } from "./ui/Notice";
import { ScreenFrame } from "./ui/ScreenFrame";
import { TierSettings } from "./TierSettings";

function MemberSection({ member }: { readonly member: Member }): JSX.Element {
  const text = messages.value;
  const nameId = useId();
  return (
    <section class="member" aria-labelledby={nameId}>
      <h2 id={nameId}>{member.name}</h2>
      <p class="hint">{member.role === "parent" ? text.roleParent : text.roleReader}</p>
      {member.tier === null ? null : <TierSettings editor={member.tier} />}
      <AppLanguage editor={member.appLanguage} />
      <BookLanguages editor={member.editor} title={fill(text.bookLanguagesOf, { name: member.name })} level={3} />
    </section>
  );
}

export function HouseholdScreen({ logic }: { readonly logic: Logic }): JSX.Element {
  const text = messages.value;
  const { household } = logic;
  return (
    <ScreenFrame title={text.householdTitle} back={logic.navigation.back}>
      <Status message={household.notice.value === "householdLoading" ? "householdLoading" : null} />
      <Alert message={household.notice.value === "householdLoading" ? null : household.notice.value} />
      {household.members.value.map((member) => (
        <MemberSection key={member.id} member={member} />
      ))}
    </ScreenFrame>
  );
}
