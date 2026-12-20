# Screens

The screens of the browser app. `App` shows one screen at a time, the one
that `src/logic` chooses. A component renders signals of the logic and
passes events to it; it decides nothing.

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

## Decisions

- A live region stays in the page while it is empty. `App` renders the
  notices about reading sessions once, outside the screen. Reason: assistive
  technology announces text that appears in a region it already knows, and
  announces a filled region that enters the page with a screen once more.
- A form holds no bounds of a book or a summary. It shows the rejection of
  the core server. Reason: the domain holds each bound once (BOOK-001,
  SUM-001).
- After a restart the app shows the screen of the submitted reading session
  again, until the next reading session starts. Reason: the assessment
  arrives after the summary, and a reader finds the summary next to it.
