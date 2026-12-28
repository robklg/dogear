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
The browser app shall compute the elapsed reading time as the sum of the stored
reading intervals, the running one up to the clock of the device.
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
If an answer of the core server lacks a reading session, an ended reading
interval or a hand-in that it had confirmed, then the browser app shall send the
facts that it holds of that reading session again.
Rationale: a core server that was restored from a backup lacks what the
device still holds. A timer that runs, here or on another device, lacks
nothing.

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

### DEVICE-010 The books are kept on the device
The browser app shall keep the list of books that the core server answered
last, with their covers, for the account that signed in last, until that
account is signed out.
Rationale: a reader can choose a book without the core server.

### DEVICE-011 A discarded reading session is discarded everywhere
When a reader discards a reading session, the browser app shall repeat the
discard until the core server answers, and show that reading session no more
meanwhile.
Rationale: a reader who gave up a reading session does not meet it again on
another device.

### DEVICE-012 What ended on another device is forgotten
If a reading session that is unfinished on the device was handed in or
discarded elsewhere, then the browser app shall forget it, unless it holds
text or unsent photos, which it keeps for the reader (DEVICE-007). It shall
tell a reader who was in that reading session that it ended.
Rationale: the reader decided already, and only their own work needs another
decision. Time that was seen counting does not vanish without a word.

### DEVICE-013 Bookmarks are kept on the device
The browser app shall keep the bookmarks and the retellings that the core
server answered last, for the account that signed in last, until it is signed
out, and take in at once what the reader hands in or finishes on the device.
Rationale: a book opens where the reader left off also without a connection.

### DEVICE-014 Answers are kept
The browser app shall keep each answer to a question of a reading session, each
stated reading time and the message that the pages are complete on the device
until the core server has answered.
Rationale: a reader answers without a connection, and the questions are made
without the message only a day later.

### DEVICE-015 The finished books are kept on the device
The browser app shall keep the finished books and their statistics that the core
server answered last, for the account that signed in last, until it is signed out,
and take in at once what the reader finishes or hands in on the device.
Rationale: a book stands on the same shelf with and without a connection.

### DEVICE-016 A reading session keeps the goals of its start
When a reader starts a reading session, the browser app shall keep the goals
that the device holds of the account with it, and send them with its start.
Rationale: a reading session can start without a connection, and the goals can
have changed before it is sent.

### DEVICE-017 The balance and the streak are kept on the device
The browser app shall keep the balance and the streak that the core server
answered last, for the account that signed in last, until it is signed out.
Rationale: a reader sees what they earned also without a connection.

### DEVICE-018 The length of the average is chosen and kept on the device
The browser app shall let an account choose 10, 20, 30 or 50 reading sessions
for the moving average, keep that number on the device, and take 30 without
one.
Rationale: it is a way to look at a graph and changes nothing that is
recorded.

### DEVICE-019 The words are kept on the device
The browser app shall keep the unknown words that a reader names, those that
they deselected and whether they are done, with the reading session on the
device, and send the words with its hand-in.
Rationale: a reload loses no typed word and selects no deselected one again. A
hand-in can wait for a connection.

### DEVICE-020 The challenge is kept on the device
The browser app shall keep the challenge that the core server answered last, and
which met one the reader opened, for the account that signed in last, until it is
signed out, and show an offered or running one up to its last day.
Rationale: a reader sees what they said yes to also without a connection.

### DEVICE-021 A challenge is answered with a connection
When a reader answers a challenge or one of its questions, the browser app shall
show what follows from the answer only once the core server has stored it, and
else say that it was not saved and let the reader answer again.
Rationale: a kept yes can meet a newer offer or a skip of another device. A right
option that shows before its answer is stored gives the answer away.

### DEVICE-022 The themes are kept on the device
The browser app shall keep the themes that the core server answered last, for
the account that signed in last, until it is signed out.
Rationale: a reader sees and finds the themes that they own also without a
connection.

### DEVICE-023 A purchase needs a connection
When a reader buys a theme, the browser app shall show it as owned only once the
core server has stored the purchase, and else say that it is not known to be
bought and ask for the themes again.
Rationale: another device can have spent the dog-ears. An answer that was lost
shows at the next one.

### DEVICE-024 Reading on keeps the work
When a reader reads on, the browser app shall keep the photos, the summary draft
and the words of the reading session, and show the photos again after the next
stop.
Rationale: reading on adds to a reading session and takes nothing back.

### DEVICE-025 The whole photo stays beside its region
While the device keeps a region or a turned photo, the browser app shall keep the
photo that it was made from beside it, with the region and the turn.
Rationale: a reader who selected too little selects again, also after a reload,
and does not need the book for it.

### DEVICE-026 What the camera asked is kept
When the browser app has asked to take a photo again while reading (SCAN-060),
the browser app shall keep that with the photo on the device, with a region or a
turned photo that replaces it, and with the photo that is taken in its place.
Rationale: a reload does not ask the same thing again. All of these show the
same pages.

### DEVICE-027 A refused photo is removed everywhere
When a reader removes a photo that the core server refuses with
`page_not_recognised`, `scans_too_many` or `page_reading_unavailable`, before or
after that answer, the browser app shall have it removed from the core server.
The retake of a refused photo sends no removal.
Rationale: the core server can keep such a photo (PRIV-006), and one without a
page can show a person. A reader who takes a photo again as asked removes none.

### STAT-006 Moving average
While five or more reading sessions of the last 52 weeks count for a line of a
graph other than the words learned (STAT-010), the browser app shall draw it as
the average of the last reading sessions that count, as many as the reader
chose, and of all of them while there are fewer, from the fifth on.
Rationale: one reading session says little, because books and days differ. An
average of fewer than five moves too much to say something.

### STAT-007 A change is larger than the noise
Where the last and the first reading sessions of the last 52 weeks that count
for a line, as many as the average takes and at most half of them, are ten or
more each, the browser app shall name a change only when their averages differ
by five or more and by more than three standard errors.
Rationale: a reader who is told of every up and down learns nothing from it,
and a new book alone moves the average.

### STAT-008 Weeks
The browser app shall count for each week from Monday the days read of the
account and their minutes, as the core server gives them (STAT-012).
Rationale: a short time of reading is reading too, and it counts on its day
before the hand-in. One first day of the week gives the same weeks on every
device.

### STAT-010 The words learned are drawn as a count
The browser app shall draw the words learned as the count after the last
reading session of each day, from the count before the last 52 weeks to today,
with a scale from zero.
Rationale: an average of a count that only grows says nothing.

### STAT-011 How a goal went in a book
Where five or more reading sessions of the last reading of a book count for a
line of averages, the browser app shall tell their average, or, where the
averages of the first and the second half of them differ by more than the noise
(STAT-007), both of those with the change.
Rationale: within one book the text stays about as hard, so a change tells
something of the reader. An average says something of a book that is too short
to show a change.

### STREAK-002 A streak stands until a day is missed
While the last day of the streak that the core server answered is yesterday or
later by the date of the device, the browser app shall take the streak as
standing, and else as none.
Rationale: a reader who has not read yet today has missed nothing. The device
knows the date where the reader is, also without a connection.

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

### SHELL-002 The app opens without a network
When a person opens the browser app on a device that holds a copy of it, the
browser app shall start from that copy. Where the connection is secure, it
shall keep a copy at the first visit.
Rationale: a reader reads where there is no network, and a weak one makes
nobody wait.

### SHELL-003 A version is kept whole
When a new version is published, the browser app shall replace the copy on
the device only once it holds every file of the new version, and start it at
the next opening.
Rationale: a page of one version with the script of another does not start.

## Decisions

- The browser app asks for a retelling only while a screen shows the current
  book, and gives one up after three failures until the app is opened again.
  Reason: a model that fails once mostly fails again, and each question costs
  money.
- Until the core server has said who is signed in, the browser app shows the
  screens, the books and the stored state of the account that signed in last
  on the device, and sends nothing. Reason: a reader who opens the app during
  an outage goes on reading, or starts.
- The service worker of `src/service-worker` answers for the core server only
  with the cover of a book, which never changes. Reason: an old answer looks
  like a new one, and `src/logic` knows which data comes from the device.
- Every build serves `/sw.js`. To end the copies on the devices, serve one
  there that removes its caches and its registration. Reason: a device whose
  update finds no file goes on opening its copy.
- An expected outcome is a value. A fault is reported with `reportFault` of
  `src/logic/faults.ts`, or thrown to the fault boundary of `src/start.tsx`.
  Only `src/api/index.ts`, `src/logic/stored.ts` and the mock API of
  `src/mock/household.ts` catch. Reason: a `catch` elsewhere hides a defect,
  and one place records every fault.
