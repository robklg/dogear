# Derived

Derived values: pure calculations over facts. A calculation takes facts of
the domain as arguments and returns a value. It reads no clock, stores
nothing and is synchronous.

## Requirements

### SES-005 Reading time of a reading session
The core server shall compute the reading time of a reading session that has
stopped as the time between the moment of its start and the moment of its
stop.
Rationale: every derived value that counts time read gets it from one
calculation, and the time zone of a device does not change it.

### SCAN-002 A page is counted once
The core server shall count the words of a page that no reading session handed
in before it holds, for the reader and the book since the reader last finished
it.
Rationale: a page photographed twice is read once, and its rest counts. What
arrives late changes no count that a reader has seen. Two readings differ
slightly, so fewer than three new words in a row do not count.

### SCAN-009 Pages keep the order of the book
The core server shall order the pages of a passage by their numbers, and keep a
page without a number beside the page that it was photographed with or after.
Rationale: the app follows the story by its text, and photos are taken and
answered in any order.

### SCAN-013 One page on two photos
The core server shall take as one page two pages of different photos of a
reading session that have the same number or, where one has no number, that
have equal text or, from 30 words each, share at least 80 % of the runs of
three words of the shorter one.
Rationale: a reader takes a photo again, and two readings of one page differ.

### SCAN-014 The last photo of a page
When a reading session has several photos of one page, the core server shall
keep the one that was taken last.
Rationale: a reader takes a page again because the earlier photo was not good.
