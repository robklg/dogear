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

### SCAN-022 A retake takes the place of a bad page
When SCAN-013 matches a page of a retake with no page, the core server shall
take it as one page with a page of the photo that was taken again: one to take
again (SCAN-019), at the same place first, or one at the same place that is too
short to compare.
Rationale: a bad photo often shows no page number or a wrong one, and text that
is not on the page. No other page is lost to a retake.

### SCAN-023 A retake of a removed retake
When the photo that was taken again is a removed retake, the core server shall
take the new photo as a retake of the photo before it.
Rationale: a reader removes the useless photo in between, and the page stays
repaired.

### SCAN-014 The best photo of a page
When a reading session has several photos of one page, the core server shall
keep the best one, and of equals the one that was taken last. From the worst:
poor, clipped, partly legible, partial, any other. Of two that are clipped or
partial alike and not poor, the one with more words is better.
Rationale: a reader takes a page again because the earlier photo was not good,
and a worse photo spoils no good one.

### SCAN-019 A photo to take again
The core server shall name each photo of a reading session that gives the
passage a clipped page, a page whose legibility is not clear, or a partial page
that is neither the first nor the last of the passage, with the reason.
Rationale: a page read in part starts or ends a passage. A page that is cut off,
blurred or under a hand gives wrong text or lacks some.

### SCAN-024 A photo that is not used
The core server shall name each photo of a reading session that shows pages and
gives the passage none of them.
Rationale: a bad photo without a mark looks like a fault, until the reader knows
that another photo is better.
