# Browser app

The app in the browser of a reader or a parent. Components render, `src/logic`
decides without a browser, and `src/api` is the only caller of the core server.

## Requirements

### DEVICE-001 A reading session is stored on the device
The browser app shall keep the moments of a reading session and every change
of the summary draft in the browser's storage, restore them when it starts,
and keep the later of two changes that its tabs make.
Rationale: a reload, a crash of the browser or an outage of the core server
loses no reading time and no typed text, and a tab that holds an older state
undoes no change of another tab.

### DEVICE-002 Elapsed reading time is a derived value
The browser app shall compute the elapsed reading time from the stored start,
the stored stop and the clock of the device.
Rationale: a timer that counts stops with the page, and a stored moment does
not.

### DEVICE-003 A write is repeated until it is settled
The browser app shall keep each write of a reading session in the browser's
storage and repeat it, in order within that reading session, until the core
server confirms it or refuses it with a code that is final for the operation.
Rationale: an outage of the core server or of the network, or a fault of the
core server, loses no fact. The core server answers a repeated write with the
recorded state (SES-003). `src/logic/recovery.ts` says which codes are final.

### DEVICE-004 State on the device belongs to one account
The browser app shall send the stored state of a reading session only under
the sign-in of the account that made it, and shall show it under no other
account's sign-in.
Rationale: the readers of a household share a device, and the core server
records a write for the account whose sign-in carries it.

### DEVICE-005 Photos of pages are stored on the device
The browser app shall keep each photo of pages, with what became of it, and
each removal of a photo, in the browser's storage, and restore them when it
starts, until the reader has left the submitted reading session and the core
server has answered.
Rationale: a reload loses no photo, and brings no removed one back.

### DEVICE-006 What the core server lacks is sent again
If the core server answers that it does not know a reading session or its
stop, then the browser app shall send the facts that it holds of that reading
session again.
Rationale: a core server that was restored from a backup lacks what the
device still holds.

### DEVICE-007 Refused work stays on the device
The browser app shall keep the moments, the summary and the undelivered photos
of a refused reading session until the core server accepts them or the reader
discards them after a warning.
Rationale: only the reader can decide that their work is given up.

### DEVICE-008 A photo without an answer is sent again
While a photo has no answer, the browser app shall send it again under its
identifier, when it starts and after a growing pause.
Rationale: a reader does not photograph a page twice, and the core server
stores a repeated photo once (SCAN-004).

### DEVICE-009 A reading session holds back no other
While a write of a reading session has no answer, the browser app shall send
the writes and photos of every other reading session.
Rationale: one reading session that cannot be saved stops no other.

### FAULT-001 A fault is recorded and told
If the browser app meets an error that no code handles, an answer outside
the HTTP contract, a stored value that it cannot read or a storage that
refuses, then the browser app shall record the fault, tell the person and
keep the state on the device.
Rationale: a defect that looks like an outage or an empty screen is found
by nobody, and a reload after it loses no reading time and no typed text.

### FAULT-002 A fault record names no person
The browser app shall record of a fault only its kind, the operation, the
HTTP status, the name of the error and the places in the code.
Rationale: the message of an error and the data of an answer can hold a
name, a book title or the text of a summary.

### SHELL-001 The browser app can be installed
The browser app shall offer a web app manifest with its name, its icons and
the colour of the paper, that opens it as a standalone app at its start.
Rationale: a reader opens the app from the home screen, like any other app,
without the browser's bar.

## Decisions

- Until the core server has said who is signed in, the browser app shows the
  stored state of the account that signed in last on the device, and sends
  nothing. Reason: after a reload during an outage of the core server a
  reader sees the running reading session.
- An expected outcome is a value. A fault is reported with `reportFault` of
  `src/logic/faults.ts`, or thrown to the fault boundary of `src/start.tsx`.
  Only `src/api/index.ts`, `src/logic/stored.ts` and the mock API of
  `src/mock/household.ts` catch. Reason: a `catch` elsewhere hides a defect,
  and one place records every fault.
