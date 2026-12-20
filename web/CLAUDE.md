# Browser app

The app in the browser of a reader or a parent. Components render,
`src/logic` decides without a browser, and `src/api` is the only caller of
the core server.

## Requirements

### DEVICE-001 A reading session is stored on the device
The browser app shall keep the moments of a reading session and every change
of the summary draft in the browser's storage, and restore them when it
starts.
Rationale: a reload, a crash of the browser or an outage of the core server
loses no reading time and no typed text.

### DEVICE-002 Elapsed reading time is a derived value
The browser app shall compute the elapsed reading time from the stored start,
the stored stop and the clock of the device.
Rationale: a timer that counts stops with the page, and a stored moment does
not.

### DEVICE-003 A write is repeated until it is answered
The browser app shall keep each write of a reading session in the browser's
storage and repeat it, in the order in which the reader made the writes,
until the core server confirms or rejects it.
Rationale: an outage of the core server or of the network loses no fact. The
core server answers a repeated write with the recorded state (SES-003).

### DEVICE-004 State on the device belongs to one account
The browser app shall send the stored state of a reading session only under
the sign-in of the account that made it, and shall show it under no other
account's sign-in.
Rationale: the readers of a household share a device, and the core server
records a write for the account whose sign-in carries it.

## Decisions

- Until the core server has said who is signed in, the browser app shows the
  stored state of the account that signed in last on the device, and sends
  nothing. Reason: after a reload during an outage of the core server a
  reader sees the running reading session.
