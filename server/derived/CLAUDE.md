# Derived

Derived values: pure calculations over facts. A calculation takes facts of
the domain as arguments and returns a value. It reads no clock, stores
nothing and is synchronous.

## Requirements

### TIER-001 The tier of a reader
The core server shall derive the tier of an account as the tier that a parent
gave it, above or below that of its age, else as the tier of its age, and as the
highest tier where it has neither a given tier nor a birth date.
Rationale: an age is only the default, and a parent knows what suits a reader.
What a parent chose stays after a birthday, until they choose the tier by age.

### SCORE-001 Understanding
The core server shall derive the understanding of a reading session as 100 less
a third for each wrong answer to a basic question, rounded, once every basic
question has its answer.
Rationale: every reader gets the same three basic questions of a passage, so the
figure compares. An assessment without a question left nothing to ask.

### STREAK-001 Streak
The core server shall take a day as a streak day of an account where the reading
times that its reading sessions have on that day (SES-019) are 15 minutes or more
together, those that are not handed in included (SES-020), and derive a streak
from each run of consecutive streak days.
Rationale: a streak is a habit of reading for a while each day, however the time
is divided, and reading of today counts today.

### SCORE-002 Score
The core server shall derive the score of a handed-in reading session that has a
day (SES-015) as the points of its reading time (SCORE-003), of a day in a streak
(SCORE-007), of each practice that was done (SCORE-004) and one for each right
answer, each part apart, whatever the tier.
Rationale: effort earns, and a right answer adds a little. A score is computed
from facts, so a corrected fact or a changed rule corrects it.

### SCORE-003 Points for reading time
The core server shall derive ten points for each five minutes that a handed-in
reading session has on a day (SES-019), counting every full minute and rounding
down the points of the day so far, up to 30 minutes a day for all handed-in ones
of the reader, the one that started first on that day counted first.
Rationale: reading time is what counts, no minute is lost, and a longer day does
not have to be the goal. The limit also bounds a timer that ran on.

### SCORE-004 Points for practice
When a practice is done, the core server shall derive its fixed points, whatever
its result and beyond the limit of the day: 15 for a summary that was handed in,
5 once every inferential question of the reading session has its answer, and 5
where the reader looked for unknown words.
Rationale: practice is effort beside reading, and earns about what the same
minutes of reading earn.

### SCORE-007 Points for a day in a streak
When a handed-in reading session whose reading time is told brings one of its days
to 15 minutes, after all such ones that started before it on that day
(STREAK-001), and the day before is a streak day, the core server shall derive
five points for that day, beyond the limit of the day.
Rationale: reading each day is effort. The amount is small beside reading time and
does not grow, so a missed day costs little.

### SCORE-005 Balance
The core server shall derive the total earned of an account as the sum of the
scores of its handed-in reading sessions and the points of its met challenges
(CHAL-009), and its balance as that total less what it spent, at least zero.
Rationale: no missed day, wrong answer, skipped question or missed challenge takes
points away. Only a corrected, discarded or deleted fact, a changed rule, or a
later photo or reading session showing a timer ran on (SPEED-003) lowers the sum.

### SCORE-006 A reading session without a day
If a reading session holds no day, then the core server shall derive no score
for it.
Rationale: a reading session that was stored before this rule existed has none,
and earns nothing.

### SES-005 Time of the timer
The core server shall compute the time of the timer of a reading session as the
sum of the times between the start and the stop of each of its reading intervals
that ended.
Rationale: every derived value that counts time read gets it from one
calculation, a pause is not reading, and the time zone of a device does not change
it.

### SES-019 Reading time of a day
The core server shall count the reading time of a reading session on the day of
each reading interval, and where the reading time is shorter than the timer, take
the difference from the longest reading intervals first.
Rationale: time counts on the day it was read. A timer that ran on is the longest
reading interval, and the reading of another day is not made shorter for it.

### SES-020 A day counts before the reading time is told
While a reading session is not handed in, or a photo of it can still come and no
reading time is stated, the core server shall count the time of its timer
(SES-005) as its reading time for a streak day and for the days read.
Rationale: a day that counted before the hand-in does not disappear at the hand-in
and come back with the last photo.

### SPEED-001 A reader's own reading speed
The core server shall derive the reading speed for a reading session as the
median of the reader's last ten earlier reading sessions in that book language
with 100 words or more, once there are three, counting missing pages as
SPEED-002 does. One whose timer ran far longer (SPEED-003) by the usual speed
counts only with a stated reading time.
Rationale: a reader's own reading says the most about them. A timer that ran on
would make them look slow.

### SPEED-004 The usual speed for an age
While a reader has no reading speed of their own, the core server shall take the
words a minute of their age on that day: to 6 30, at 7 60, at 8 100, at 9 112,
at 10 133, at 11 146, from 12 165, from 15 185, from 17 190, and without a birth
date that of 12.
Rationale: to 11 these are norms of reading aloud, after that of silent reading.

### SPEED-002 Likely reading time
The core server shall derive the likely reading time of a passage as its words
divided by the reading speed, up to whole minutes, counting each page that is
named as missing with the average words of a page that was read. While photos
can still come, it shall count none.
Rationale: a missing page was read and not photographed. One that a photo still
brings must not make the score go down.

### SPEED-003 A timer that ran on
Where no reading time is stated and the timer is at least 10 minutes over the
likely reading time and more than 2 times as long by the reader's own speed, or 3
times by the usual one for their age, the core server shall take the likely
reading time as the reading time.
Rationale: a timer that runs on would earn points for all of it. The limit for
age is wider, because children of one age differ much.

### SES-009 Bookmark of a book
The core server shall derive the bookmark of a reader in a book from the reading
session that stopped last among those handed in that stopped at or after the last
finish of the book.
Rationale: a reader goes on where they left off, and a finished book starts
afresh.

### SES-011 Book progress
The core server shall derive the book progress of a reader from the reading
sessions of the book that they handed in and that stopped at or after they last
finished it, counting once a page that several of them hold.
Rationale: reading a book again starts at zero, as the bookmark does (SES-009).
A page photographed again after a stop halfway down counts once against the
pages of the book (SCREEN-045).

### SES-012 A finished book
The core server shall take a book as finished for a reader who finished it and
handed in no reading session of it that stopped at or after its last finish.
Rationale: a reader who reads a book again is reading it, as its bookmark says
(SES-009).

### SES-013 Statistics of a finished book
The core server shall derive the statistics of a finished book from the reading
sessions that the reader handed in and that stopped between its last two finishes,
or before its only one, counting once a page that several of them hold. A finish
with no such reading session since the finish before it does not count here.
Rationale: they tell the last time that the reader read the book, and a finish that
is recorded twice does not empty them.

### SES-016 What the reading of a book amounts to
The core server shall derive for the book progress and for a finished book, over
its reading sessions: their number, their reading times and scores together, the
different days of their reading intervals, the average pages of those with pages,
and how many of the unknown words named in them are learned (WORD-003), also
later.
Rationale: one calculation gives the same numbers before and after a finish. A
reading session without a photo tells no number of pages. A challenge is of a
week or of a check, and earns apart from the book.

### STAT-001 Reading speed of one reading session
Where SPEED-001 can count a handed-in reading session, its understanding
(SCORE-001) is 60 or more and its stated reading time, else its timer, is a
minute or more, the core server shall derive its reading speed as the words a
minute that SPEED-001 takes, and derive none where they are more than 600.
Rationale: reading faster without understanding is no progress. More than 600
words a minute tells of a timer that started late.

### STAT-002 Share of right inferential answers
The core server shall derive the share of right inferential answers of a reading
session, from 0 to 100, once every inferential question of it has its answer.
Rationale: a share that changes with each answer of one reading session tells
nothing yet. A reading session without such a question has none.

### STAT-016 The figures of a book
The core server shall derive as the figures of a book for a reader, over its latest
reading, the mean understanding (SCORE-001), the median reading speed (STAT-001) and,
of the reading sessions in which the reader looked for unknown words, those named per
1000 words read, each figure only where three or more of its reading sessions have it.
Rationale: together they tell how a reader gets on with a book. One reading session says
little, and pages differ in size between books, so words are counted against words.

### STAT-017 The usual figures for a book
The core server shall derive as the usual figures for a book those of STAT-016 over the
last ten reading sessions, by their starts, that have the figure and that the reader
handed in of other books of the same book language, each figure only where there are
three or more.
Rationale: a figure of a book tells something only beside what is usual for this
reader. A reader reads another language at another speed.

### STAT-003 Start of a book
The core server shall take a reading session as the start of a book where it is
the first, in the order of the stops, that the reader handed in of the book, or
the first since they finished it.
Rationale: another book changes how fast a reader reads. A book that is read
again starts afresh (SES-009).

### WORD-003 Learned word
The core server shall take a word as learned from the first moment at which a
word question about it, asked again in a later reading session or in a
challenge, was answered right. Words with the same letters in the same book
language are one word.
Rationale: a word that is known on a later day has stayed. The question in its
own reading session follows its explanation too closely to show that.

### WORD-004 Words to ask again
When a reading session is assessed, the core server shall ask again, for a word
that is not learned since it was last named, its own word question: at most
three a reading session, in the book language of that reading session, a day or
more after the word was named or asked last, the longest ago first.
Rationale: days between two questions show what stayed. Few questions keep it
short.

### WORD-012 A typing mistake finds its word
Where a passage does not hold a typed unknown word, the core server shall take it
as the one nearest word or term of the passage whose letters differ by at most one
mistake for each five letters and two in all: a letter more, less, other or
swapped with its neighbour.
Rationale: a typing mistake costs no explanation. Between two words that are as
near as each other a guess could explain the wrong one, so the word then stays as
it was typed.

### WORD-016 Neighbours by chance are no near match
When the core server looks for a near match, the core server shall take no words
together over a punctuation mark that ends a clause, and a word typed without a
space or a hyphen as several only where the first and the last of them have three
letters or more.
Rationale: such words are no term of the book. "Along", typed from a page
without a photo, would else become "a long".

### STAT-009 Words learned
The core server shall derive for each handed-in reading session the number of
words of its book language that are learned up to and including it, and none
while that number is zero.
Rationale: a count that is whole for each reading session needs no other to be
drawn.

### CHAL-003 When a challenge is due
The core server shall take a challenge as due on one day in three, drawn from the
account and the date, once seven days have passed since the reader's first
handed-in reading session with a day and since the last offer, and the last
challenge was skipped or its last day is over.
Rationale: a surprise comes on no fixed day. One challenge at a time stays
something extra, and a draw from facts gives each device the same answer.

### CHAL-004 Which challenge is offered
The core server shall offer only a challenge whose goal the account has, or that
has none, and for which the reader's reading gives its numbers, and one of another
kind than the last where there is one. Among several it shall draw one from the
account and the date, apart from the draw of CHAL-003.
Rationale: a challenge practises what the reader chose to improve. More reading
time serves every goal. One draw for both would choose the same kind each time.

### CHAL-005 The challenge of a reading speed
The core server shall ask for 15 % more than the median of the reader's last ten
reading speeds (STAT-001) in the book since its last finish, once there are three
and up to 300 words a minute, and take it as met by one reading session of the run
in that book with that speed.
Rationale: STAT-001 gives a speed only where the basic questions were passed. A
smaller step lies within the noise of one reading session. More than 300 words a
minute is skimming.

### CHAL-006 The challenge of a reading time
The core server shall ask for a quarter more than the minutes of the reader's
usual week, rounded up to five minutes, from 30 to 210, only where that is more
than usual, and take it as met once the reading times of the run reach it.
Rationale: one number for everybody is out of reach for one reader and nothing for
another. A usual week is the average of those with reading among the last four.

### CHAL-007 The challenge of earlier words
The core server shall ask the word questions of five words named or asked last a
day or more ago in the book language of the last handed-in reading session, those
not learned first, the longest ago first, and take it as met with four right
answers.
Rationale: days between two questions show what stayed. One slip still leaves it
met.

### CHAL-008 The run of a challenge
The core server shall count for an accepted challenge the reading intervals of
handed-in reading sessions that started at or after its acceptance on one of the
seven days from that of the acceptance on, and for a reading speed the reading
sessions that started so, also when they arrive later.
Rationale: a challenge asks something of the reading that follows it, and a speed
is measured over a whole passage.

### CHAL-009 Points of a met challenge
When a challenge is met, the core server shall derive its fixed points for it,
apart from every score and beyond the limit of the day: 30 for a reading speed,
40 for a reading time and 15 for earlier words.
Rationale: a week or a check of words is no single reading session. A challenge a
week earns far less than daily reading does.

### THEME-002 Owned themes
The core server shall take a theme as owned by an account where it is the light
or the dark one, where the account bought it, or where the reading of the account
meets its condition (THEME-003).
Rationale: a changed rule or a corrected fact counts for every reader, so what is
earned is derived and not stored.

### THEME-003 The conditions of the earned themes
The core server shall take the condition of a theme as met by a streak of 30 days
that the reader had at any time, by five different books that the reader
finished, whatever they read in them since, or by five met challenges of any
kind.
Rationale: a missed day or a book that is read again takes no theme away. A
challenge comes about every ten days, so five met ones are rare, and each reader
can reach them whatever their goals.

### THEME-004 Prices
The core server shall derive the price of a theme from the weeks of regular
reading that it takes, at 350 points a week: two weeks for the first theme and
four and six for the later ones.
Rationale: 20 minutes a day earn 40 points, a day in a streak 5, and the
questions and a practice the rest. A price in weeks stays right when the points
change.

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

### SCAN-045 What each photo gives
The core server shall tell for each page on each photo of a reading session
whether the photo gives the passage that page, its number (SCAN-047), and why it
is better taken again, if it is (SCAN-019).
Rationale: of a photo of two pages, a reader needs to know which one counts and
which one to take again.

### SCAN-047 The number by which a reader is told of a page
The core server shall tell the number of a page that readable photos show. For any
other page it shall tell the one that follows from such a page beside it on a
photo, else its own if confirmed (SCAN-048), else the one that follows from a
confirmed page beside it, else none, and none for a page of SCAN-049.
Rationale: a misread number sends a reader to a page that they did not read.

### SCAN-048 A confirmed number that only a poor photo shows
Where only pages of poor legibility show a number, the core server shall take it as
confirmed if it fits that of the page beside it on a photo, also such a number, or
that of a readable page photographed directly before or after it, unless this
confirms two numbers on one photo that do not fit each other.
Rationale: two numbers that follow each other are seldom both misread.

### SCAN-049 Two pages taken as one
Where one page of the passage is the left page of one photo of two pages and the
right page of another, or both pages of one photo without a number that a readable
page shows, the core server shall tell no number of it and derive none from it.
Rationale: a number that was misread on two pages makes them one, and it is wrong
for one of them at least.

### SCAN-050 A number that the photo itself contradicts
Where the number that SCAN-047 tells of a page does not follow from the one that a
readable page beside it shows on a photo, the core server shall tell for that photo
the one that follows, or none where the page is readable and shows a number itself.
Rationale: a misread number or a retake of another spread can join pages that
differ, and the readable page on the photo shows it.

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

## Decisions

- Points are earned for effort. A result earns in two places: one point for
  each right answer (SCORE-002) and the points of a met challenge (CHAL-009).
  A statistic and a finish earn no points. Reason: a hard book earns as much as
  an easy one.
- A fact stores what a reader did, never what it earned. Reason: a changed rule
  recomputes every reading session.
- A term, for a near match (WORD-012), is one or more whole printed words that
  follow each other in a clause, however many spaces and hyphens divide its
  letters there or as typed. A word at either end belongs to it only where it
  takes a mistake away. Reason: a reader who doubts how a compound is written
  finds it, without the short word beside it.
- The numbers of a rule are named values in one place, and the skills, the
  challenges and the themes are lists. Reason: a new one is a new entry.
