# Screens

The screens of the browser app: `App` shows the one that `src/logic` chooses.

## Requirements

### SCREEN-001 The focus follows the screen
When the screen changes, the browser app shall move the focus to the one
level-one heading of the new screen.
Rationale: a reader who uses a keyboard or a screen reader continues at the
top of the new screen.

### SCREEN-002 An outage does not stop a reading session
While the core server is unreachable, the browser app shall let a reader
stop reading, write the summary and submit it.
Rationale: an outage costs a reader no reading time and no typed text
(DEVICE-001, DEVICE-003).

### SCREEN-003 A waiting write is told
While a write of a reading session waits on the device, the browser app
shall say in a live region that it is saved on the device and is sent later.
Rationale: a reader who cannot tell whether the work is safe writes it again
or keeps the page open in doubt.

### SCREEN-004 A rejection is told until it is dismissed
If the core server rejects a write of a reading session, then the browser
app shall show the message of the rejection code in a live region until the
reader dismisses it or submits the write again.
Rationale: a rejected write is not recorded, and only the reader can act on
it.

### SCREEN-005 An unanswered form keeps its values
If the core server does not answer a sign-in or the addition of a book, then
the browser app shall keep the values of the form and say that the core
server is unreachable.
Rationale: the addition of a book is not idempotent, so the browser app
sends it once. The reader sends it again without typing again.

### SCREEN-006 A candidate fills the form
When a reader or a parent chooses a candidate, the browser app shall fill the
form to add a book with what the catalogue knows, keep what the person typed
for the rest, and let every value be changed.
Rationale: an edition differs from the book in the reader's hands, and only the
reader can see that.

### SCREEN-007 A book shows its cover
Where a book has a cover, the browser app shall show the cover next to its title
in the list of books and while the reader reads it. A book without a cover shall
show its title alone.
Rationale: a child recognises a book by its cover sooner than by its title.

## Decisions

- A live region stays in the page while empty, and `App` renders the reading
  session notices once, outside the screen. Reason: assistive technology
  announces text that appears in a known region, not one that enters filled.
- A form holds no bounds of a book, search or summary; it shows the rejection.
  Reason: the core server holds each bound once (BOOK-001, SUM-001).
- After a restart the app shows the submitted reading session again until the
  next one starts. Reason: the assessment arrives after the summary.
