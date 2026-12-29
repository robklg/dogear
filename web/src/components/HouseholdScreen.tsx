import type { JSX } from "preact";

import type { Household, Logic, Member } from "../logic";
import { messages } from "../messages";
import { Link } from "./ui/Link";
import { Alert, Status } from "./ui/Notice";
import { ScreenFrame } from "./ui/ScreenFrame";

/** That the accounts are on their way, or why there are none. */
export function HouseholdNotice({ household }: { readonly household: Household }): JSX.Element {
  const notice = household.notice.value;
  return (
    <>
      <Status message={notice === "householdLoading" ? "householdLoading" : null} />
      <Alert message={notice === "householdLoading" ? null : notice} />
    </>
  );
}

interface MembersProps {
  readonly members: readonly Member[];
  /** Where the screen of a reader is. */
  readonly href: string;
  readonly open: (readerId: string) => void;
}

/** The accounts by name and role. Only a reader can be opened. */
export function Members({ members, href, open }: MembersProps): JSX.Element {
  const text = messages.value;
  return (
    <ul class="members">
      {members.map((member) => (
        <li key={member.id}>
          {member.role === "reader" ? (
            <Link
              href={href}
              open={() => {
                open(member.id);
              }}
            >
              <span>{member.name}</span> <span class="hint">{text.roleReader}</span>
            </Link>
          ) : (
            <p>
              <span>{member.name}</span> <span class="hint">{text.roleParent}</span>
            </p>
          )}
        </li>
      ))}
    </ul>
  );
}

export function HouseholdScreen({ logic }: { readonly logic: Logic }): JSX.Element {
  const { household, navigation } = logic;
  return (
    <ScreenFrame title={messages.value.householdTitle} back={navigation.back}>
      <HouseholdNotice household={household} />
      <Members
        members={household.members.value}
        href={navigation.pathOf("householdReader")}
        open={household.choose}
      />
    </ScreenFrame>
  );
}
