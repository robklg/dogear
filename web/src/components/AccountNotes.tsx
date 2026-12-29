import type { JSX } from "preact";

import { KeptPhotosNote } from "./KeptPhotosNote";
import { ParentSeesNote } from "./ParentSeesNote";

interface AccountNotesProps {
  /** Whether the account is that of a reader, who is told what a parent sees. */
  readonly forReader: boolean;
  /** For how many days the core server keeps the photos of pages, or null where it keeps none. */
  readonly days: number | null;
}

/** What the account screen tells a person about what is seen and kept of them, each note a paragraph of its own. */
export function AccountNotes({ forReader, days }: AccountNotesProps): JSX.Element | null {
  return !forReader && days === null ? null : (
    <div class="part">
      {forReader ? <ParentSeesNote /> : null}
      <KeptPhotosNote days={days} />
    </div>
  );
}
