# API

The endpoints of the HTTP contract and the composition root of the core
server.

## Requirements

### API-001 A refusal is a code
The core server shall answer every request that it refuses with a status and
a code that the HTTP contract lists.
Rationale: the browser app turns the code into text in the language of the
reader.

### API-002 A fault is answered with a code
If a fault occurs while the core server handles a request, then the core
server shall answer with status 500, the code `internal_error` and the ID of
the request, and shall write one log line at level error.
Rationale: the browser app gets a code for a fault as it does for a refusal,
and the ID leads from the answer to the log line.

### API-003 A statistic is a key and a value
The core server shall answer with each statistic as a key and a whole number,
and the browser app shall show only the keys that it has a name for.
Rationale: a statistic is added without a change of the HTTP contract, and a
copy of the app that a device still holds meets no answer outside it
(FAULT-001).

### ACC-004 The sign-in travels in a protected cookie
The core server shall give a sign-in to the browser in a cookie that scripts
cannot read and that other sites cannot send.
Rationale: a script injected into the page cannot take over the account.

### PRIV-009 Kept photos are for a maintainer
The core server shall give a kept photo and a raw answer to the command
`export-kept` only, and to no request of the HTTP contract.
Rationale: whoever runs a command on the instance reaches its database already.
A request would open what a photo shows to a device.

### KEPT-001 The retention period is chosen explicitly
If `DOGEAR_KEEP_PHOTOS` holds anything but `on`, for seven days, or a whole
number of days from 1 to 30, then the core server shall refuse to start. Without
a value, the core server shall have no retention period.
Rationale: photos of a household are kept only where its configuration says so.

### KEPT-002 From a complaint to the evidence
When a maintainer runs `export-kept` with a reader, a book, a day, a page, a
word, a reading session or a photo, the core server shall write as one archive
what it kept of each reading session that matches all of them, with what it
stores of that reading session.
Rationale: a complaint names what a person saw and no identifier.

### BOOK-006 The catalogue is chosen explicitly
If the configuration names no known catalogue, then the core server shall
refuse to start.
Rationale: searches leave the instance only where the configuration says so.

### BOOK-014 The fallback catalogue is chosen explicitly
If the configuration names no known fallback catalogue, or names `google_books`
without a key, then the core server shall refuse to start.
Rationale: as BOOK-006, and a key that is missing would make every fallback
search fail.

### WORD-021 The dictionary is chosen explicitly
If `DOGEAR_DICTIONARY` holds anything but `wiktionary`, `fixed` or `none`, or
`DOGEAR_DICTIONARY_CONTACT` holds what a header cannot carry, then the core
server shall refuse to start. Without a value, the core server shall have no
dictionary.
Rationale: a word leaves the instance only where its configuration says so.

### ASM-009 A fault in background work stops no other work
If a fault occurs in background work, then the core server shall write one
log line at level error and go on with the work after a wait that grows
while faults repeat.
Rationale: a person learns of the fault, one reading session that cannot be
assessed stops no other assessment, and an outage of the database does not flood
the log.

### ASM-010 A given-up assessment is reported
When the core server gives up an assessment, the core server shall write the log
line of the last attempt at level error.
Rationale: a reading session then stays without questions, and only a person can
repair what made every attempt fail.

### SYS-002 A core server without background work is restarted
If the background work has ended, then the core server shall answer a
request for its health with status 503 and the code
`background_work_stopped`.
Rationale: Kubernetes restarts an instance that assesses no reading session.

## Decisions

- `models.py` and `server/` are generated from `api/openapi.yaml`. An
  endpoint is a method of a class in `services/` that implements the
  generated interface and calls one use case.
- The bounds of a value, such as the length of a title, live in the domain
  and not in the HTTP contract. Reason: the browser app receives the specific
  code of a refusal.
- The property `score` serves an earlier copy of the browser app, which refuses
  an answer without it or with less than 1. The app reads `earned`. Reason: a
  device opens with the copy that it holds (SHELL-002).
- A request body that holds the character U+0000 in a text is malformed.
  Reason: PostgreSQL stores no such character in text.
