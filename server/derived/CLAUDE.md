# Derived

Derived values: pure calculations over facts. A calculation takes facts of
the domain as arguments and returns a value. It reads no clock, stores
nothing and is synchronous.

## Requirements

### TIER-001 The tier of a reader
The core server shall derive the tier of an account as the higher of the tier of
its age and the tier a parent gave it, and as the highest tier where it has no
birth date.
Rationale: a parent can ask more of a reader than their age does. An account
without a birth date is asked as before.

### SCORE-001 Understanding
The core server shall derive the understanding of a reading session as 100 less
a third for each wrong answer, rounded, once every question has its answer.
Rationale: a third for each of at most three questions. A summary without a
question left nothing to ask, so it is understood fully.

### SCORE-002 Score
The core server shall derive one star for a reading session without a photo of
pages, and else a star for each full five minutes of reading time, at least one,
one more from an understanding of 60 and two from 80. The highest tier gets ten
points for each star.
Rationale: reading time is what counts, and understanding adds a little. A score
is computed from facts, so a corrected fact corrects it.

### SES-005 Reading time of a reading session
The core server shall compute the reading time of a reading session that has
stopped as the time between the moment of its start and the moment of its
stop.
Rationale: every derived value that counts time read gets it from one
calculation, and the time zone of a device does not change it.

### SES-009 Bookmark of a book
The core server shall derive the bookmark of a reader in a book from the reading
session that stopped last among those handed in that stopped at or after the last
finish of the book.
Rationale: a reader goes on where they left off, and a finished book starts
afresh.

### SCAN-002 Every page of a passage counts
The core server shall count for a reading session the words of each page of its
passage, also of a page that another reading session holds.
Rationale: a reader photographs what they read, and a page that is read again is
read. A page on two photos is in the passage once (SCAN-013).

### FOLLOW-007 Absent pages are told
The core server shall divide a passage where a page is missing, where without page
numbers the text does not run on, or where the legibility of a page is poor, and
leave out the page of poor legibility.
Rationale: a model that reads on over a gap tells what happened in it, and the
text of a blurred page is often made up.

### FOLLOW-008 Which reading sessions come before
The core server shall take as earlier the handed-in reading sessions with text of
the reader and the book since its last finish, by the middle page number where each
has numbers, else by the moment of the stop.
Rationale: a reader can read parts of a book in another order, and one misread
number changes no middle.

### SCAN-009 Pages keep the order of the book
The core server shall order the pages of a passage by their numbers, and keep a
page without a number beside the page that it was photographed with or after.
Rationale: the app follows the story by its text, and photos are taken and
answered in any order.

### SCAN-013 One page on two photos
The core server shall take as one page two pages of different photos of a
reading session that have the same number, apart from those of SCAN-030, or,
where one has no number, that have equal text or, from 30 words each, share at
least 80 % of the runs of three words of the shorter one.
Rationale: a reader takes a photo again, and two readings of one page differ.

### SCAN-030 Two pages with one number
Where two whole and clear pages, of which one has 30 words or more, show the
same number and share less than 20 % of the runs of three words of the shorter
one, or that one has none, the core server shall take them as two pages.
Rationale: one of the numbers was read wrongly, and no page is lost to that, also
not to a caption or a picture.

### SCAN-033 A page without text on two photos
Where two pages without text do not show the same number, the core server shall
take them as one page only where they lie on the same side of one page that both
photos show, or by SCAN-022.
Rationale: nothing on a picture page tells it from another one, and a picture
that is photographed twice counts once.

### SCAN-031 The page that keeps the number
Where two pages of a passage show one number, the core server shall keep it for
the only one that it fits: by the facing page, else by the pages photographed
before and after. It shall treat each other page as one without a number
(SCAN-013, SCAN-026), and name no missing page around them when it fits none or
several.
Rationale: the pages around a number tell whether it was read rightly.

### SCAN-022 A retake takes the place of a bad page
When SCAN-013 matches a page of a retake with no page, the core server shall
take it as one page with a page of the photo that was taken again: one to take
again (SCAN-019), at the same place first, or one that is too short to compare,
with the same number or at the same place.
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
without text, poor, clipped, partly legible, partial, any other. Of two that are
clipped or partial alike and not poor, the one with more words is better.
Rationale: a reader takes a page again because the earlier photo was not good,
and a worse photo spoils no good one.

### SCAN-034 A retake that shows a picture
When a retake shows a page without text in place of a page of poor legibility,
the core server shall keep the page without text.
Rationale: a model makes up words on a blurred picture. Without the retake, the
number of the picture may be misread.

### SCAN-019 A photo to take again
The core server shall name each photo of a reading session that gives the
passage a clipped page, a page whose legibility is not clear, or a partial page
that is neither the first nor the last with text, with the reason.
Rationale: a page read in part starts or ends a passage. A page that is cut off,
blurred or under a hand gives wrong text or lacks some.

### SCAN-024 A photo that is not used
The core server shall name each photo of a reading session that shows pages and
gives the passage none of them.
Rationale: a bad photo without a mark looks like a fault, until the reader knows
that another photo is better.

### SCAN-026 The place of a page without a visible number
Where a photo shows no number of a page, or the page is of poor legibility, the
core server shall place it next to the numbered page on the same photo, else
between the numbered pages photographed before and after it, where their numbers
leave room for it and at most two pages more.
Rationale: every page has a number, also where none is printed or in the photo,
and a reader photographs in the order of the book.

### SCAN-027 Missing pages
Where two page numbers leave room for one or two pages more than may belong
between them, counting each page of a stray number that was photographed there,
the core server shall name those as missing, unless SCAN-035 withdraws them. A
stray number is one that no other page number comes within three of.
Rationale: a stray number is mostly read wrongly, and so is a larger jump.

### SCAN-029 No doubtful missing page
The core server shall name no missing page between two pages of one photo, or
before a page of unknown place that was photographed after both, and none at all
while more pages without a number were photographed between two numbers than
they leave room for.
Rationale: then the photos do not tell what is missing, and a false warning is
worse than a missed one.

### SCAN-035 The text withdraws a missing page
Where the text runs on between the pages with text around missing pages,
directly or in the order of the photos over the pages photographed between, the
core server shall name no missing page there.
Rationale: a number is misread, or the page holds only a picture. The text of
two pages that follow each other shows it.

### SCAN-036 Missing pages without page numbers
Where no photo of a reading session shows a page number, the core server shall
name a missing page at each of at most three breaks between photos over which the
text does not run on, unless another photographed page may belong there, or all
pages may run on in another order.
Rationale: a forgotten page is photographed after the others, photos in no order
of the book tell nothing, and a false warning is worse than a missed one.

### SCAN-037 Which page breaks are checked
The core server shall have a page break checked only where its answer can change
what SCAN-035 or SCAN-036 names, and only between two whole and clear pages with
text of different photos.
Rationale: a check costs money and time, and a page that is cut off ends or
starts at the wrong word.
