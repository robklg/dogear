# Screens

The screens of the browser app: `App` shows the one that `src/logic` chooses.

## Requirements

### SCREEN-001 The focus follows the screen
When the screen changes, the browser app shall focus the level-one heading of the new screen.
Rationale: a keyboard or screen reader user continues at the top.

### SCREEN-002 An outage does not stop a reading session
While the core server is unreachable, the browser app shall let a reader stop reading, write
the summary and submit it.
Rationale: an outage loses no time or text (DEVICE-001, DEVICE-003).

### SCREEN-003 A waiting write is told
While a write of a reading session waits on the device, the browser app shall say in a live
region that it is saved on the device and is sent later.
Rationale: a reader in doubt whether the work is safe writes it again.

### SCREEN-004 A rejection is told until it is dismissed
If the core server rejects a write of a reading session, then the browser app shall show the message
of the rejection code in a live region until the reader dismisses it or submits the write again.
Rationale: a rejected write is not recorded, and only the reader can act.

### SCREEN-005 An unanswered form keeps its values
If the core server does not answer a sign-in or the addition of a book, then the browser app shall
keep the values of the form and say that the core server is unreachable.
Rationale: adding a book is not idempotent; the reader resends without retyping.

### SCREEN-006 A candidate fills the form
When a reader or a parent chooses a candidate, the browser app shall fill the form with what the
catalogue knows, keep what the person typed for the rest, and let every value be changed.
Rationale: only the reader can see how an edition differs from their book.

### SCREEN-007 A book shows its cover
Where a book of the household is shown, the browser app shall show its cover, or a plain cover with
its title where it has none or the picture does not load.
Rationale: a child recognises a book by its cover sooner than by its title.

### SCREEN-008 The reading screen asks nothing
While a reading session runs, the browser app shall show the book, the elapsed reading time,
one sentence that the time keeps counting and the action to stop, in the dark theme with no app bar.
Rationale: a reader puts the phone down, and nothing calls them back to it.

### SCREEN-009 Back keeps what was typed
When a person returns to a screen with Back, the browser app shall show the values typed on it.
Rationale: a reader who goes back to check something does not type it again.

### SCREEN-010 The books screen offers the current book
While the household has books, the books screen shall show the current book large with the action
to start reading it, and the other books as covers that each make their book the current book.
Rationale: a reader starts reading with one tap, most often in the book they read last.

## Decisions

- A live region stays in the page while empty, and `App` renders the reading session notices
  once, outside the screen, except the assessment, which the result screen tells. Reason:
  assistive technology announces text that appears in a known region.
- A form holds no bounds of a book, search or summary; it shows the rejection. Reason: the
  core server holds each bound once (BOOK-001, SUM-001).
- After a restart the app shows the submitted reading session again until the next one
  starts. Reason: the assessment arrives after the summary.
- A chosen screen has a path in `src/logic/navigation.ts`; a reading session and a sign-out
  override it. Reason: Back and a reload work as on any page, and never leave a reading session.
