# Application

The use cases of the core server and the ports they need.

## Requirements

### ACC-001 One answer to wrong credentials
If the name or the password of a sign-in is wrong, then the core server
shall refuse it with one code for both.
Rationale: a different answer would tell a stranger which names exist.

### ACC-002 End of a sign-in
The core server shall end a sign-in on sign-out, and 90 days after it
started.
Rationale: a device that is lost or shared does not stay signed in forever.

### SES-004 A reading session belongs to its reader
If an account asks for a reading session of another account, then the core
server shall answer as for a reading session that does not exist, apart from a
parent who asks for that of a reader (SES-021).
Rationale: an identifier of a reading session gives no access to it.

### TIER-004 Who sees a birth date
The core server shall answer with a birth date and a given tier only to a parent,
and with the tier to the account itself.
Rationale: a birth date is personal, and the device of a reader needs only the
tier.

### SES-006 Unfinished reading sessions are listed
When a reader asks for them, the core server shall answer with each reading
session of the reader that is not handed in, in the order in which they started.
Rationale: a reader goes on with a reading session that another device
started, or that a browser lost.

### SES-007 A discarded reading session is deleted
When a reader discards a reading session that is not handed in, the core server
shall delete it with its reading intervals, scans, pages, page breaks and story
notes, and refuse a later start with its identifier.
Rationale: the reader decides that it is gone, and another device that still
holds it sends it again (DEVICE-006).

### SCAN-001 What a photo of pages shows is stored
When a reader sends a photo of pages of a reading session, the core server shall
store the number, the text, the word count, the framing and the legibility of
each page that is read on it, its orientation where the page reader names one,
and the model that read it.
Rationale: statistics count the words, the app follows the book by its text,
and the framing, the legibility and the orientation tell which photo is better
taken again or turned.

### SCAN-004 A repeated photo
When a photo is repeated with the identifier of a recorded scan, the core
server shall answer with the recorded pages and read nothing.
Rationale: the answer to a photo can be lost, and a second reading costs money
and can differ.

### SCAN-017 The counts of a reading session
When a reader asks for a reading session, the core server shall answer with
the number of words and of pages that it counts for it.
Rationale: the screens show one count, and only the core server knows which
photos show the same page.

### SCAN-010 A removed photo
When a reader removes a photo of a reading session, the core server shall
remove its pages with their text and words, store no page of it that is read
afterwards, and keep counting it among the photos of the session.
Rationale: a reader takes a wrong or blurred photo, also one whose answer was
lost, and the count keeps the bound of SCAN-003.

### SCAN-020 A retake
When a photo is sent as a retake, the core server shall store of which photo it
is one, and remove nothing of that photo.
Rationale: when the reader removes the retake, the earlier page counts again.

### SCAN-038 A photo waits for its page breaks
When a photo is stored or removed, the core server shall have each page break of
SCAN-037 checked that has no answer, and store the answers with the model and
the version of the instructions, before it answers.
Rationale: a warning that shows and then vanishes confuses a reader, and an
answer that is stored is not paid for twice.

### SCAN-039 A failed check changes nothing
If the assessment worker gives no answer on a page break, then the core server
shall store the photo and name the missing pages as without that check.
Rationale: the check helps where it works, and a photo is never lost to it.

### PRIV-006 Photos and raw answers kept for a while
Where the instance has a retention period, the core server shall keep each
photo of pages before it is read, and each raw answer about its pages, about
its underlines and about the assessment of a reading session, the last with what
the dictionary said of its words.
Rationale: a page, an explanation or a question that is wrong can only be looked
into with what the model saw and what it returned.

### PRIV-007 The end of the retention period
When the retention period of a kept photo or of a raw answer about an assessment
is over, the core server shall delete it within an hour, a photo with its raw
answers. While the instance has no retention period, the core server shall
delete all that it kept.
Rationale: a photo can show a child or a room, so it goes when the accounts were
told that it goes.

### PRIV-008 What a reader removes is not kept
When a reader removes a photo, the core server shall delete the kept photo, its
raw answers and those about the assessment of its reading session, and keep
nothing of that photo afterwards. When a reading session is deleted, the core
server shall delete all that it kept of it.
Rationale: what a reader removes is gone, also for a maintainer. A raw answer
about the passage quotes the removed page.

### PRIV-011 The end of a looked-up word
When an answer of the dictionary is 90 days old, the core server shall delete it
within an hour. While the instance has no dictionary, the core server shall
delete every such answer.
Rationale: the words name no reader, and still they come from what children
read. They are stored only while they save a request.

### RETELL-001 A retelling is written once
When a reader asks for the retelling of a handed-in reading session in a
language, the core server shall answer with the stored one, or have it written
from the quoted events and characters of its story notes and store it with the
model and the version of the instructions.
Rationale: an answer that is stored is not paid for twice, and a note without
its quote is used nowhere (FOLLOW-003).

### RETELL-002 A retelling matches its notes
When the story notes of a reading session are replaced or removed, the core
server shall remove its retellings. While its notes are pending, it shall
answer that the retelling is awaited.
Rationale: a retelling of other photos tells a reader what they did not read.

### ASM-002 Every hand-in gets its assessment
When a reading session is handed in, the core server shall make its assessment
pending in the same unit of work, due 24 hours later.
Rationale: a failure between the two would leave a reading session that is never
assessed, and a device that tells nothing more still gets its questions.

### ASM-013 Pages complete
When the device tells that all photos of a handed-in reading session have their
answer, the core server shall make its pending assessment due at once, in the
language given.
Rationale: photos can be sent long after the hand-in, and the reader reads the
questions in the app language of their device.

### ASM-014 Assessment of the passage
If the pages change while an assessment is made, then the core server shall not
store it. Where no page has text, it shall make none.
Rationale: an answer is of the pages that it was made from, and without text
there is nothing to check a summary against.

### ASM-003 A failed assessment is tried again
If the assessment worker gives no usable answer, then the core server shall
try again after a wait that grows, at most five times in all.
Rationale: a short outage loses no assessment, and a bound keeps the cost of one
reading session predictable.

### ASM-015 Too few usable questions
If fewer than three basic questions, or none of the inferential questions that
were asked, can be used, then the core server shall take the answer of the
assessment worker as unusable (ASM-003).
Rationale: understanding needs all three. One inferential question less is
better than a wait and the cost of another request.

### RETELL-004 A retelling waits for the quiz
While a reading session has a question without an answer, or one can still
come, the core server shall answer that its retelling is awaited.
Rationale: a retelling tells what the questions ask.

### RETELL-005 A retelling is written for a tier
When the core server has a retelling written, the core server shall tell the
assessment worker the ages of the reader's tier, derived from their age on the day
(UTC) on which the reading session stopped last and from the tier that a parent gave
them, whenever that was, and nothing else about the reader.
Rationale: words that suit one tier are too simple or too hard for another. A tier
that a parent gives counts at once, as it does for the questions.

### ASM-008 An attempt is counted before it is made
When the core server takes a pending assessment, the core server shall count
the attempt and make the assessment due after a wait that is longer than an
attempt may take, before it asks the assessment worker.
Rationale: an attempt that ends in a fault, or with the process, is tried
again later and holds up no other assessment, and no second instance makes
the same attempt meanwhile.

### FOLLOW-001 Story notes of a passage
When the pages of a reading session or the answers on its page breaks change, the
core server shall have the story notes of its whole passage written in the
language of the book, 5 seconds after the last change.
Rationale: a summary is checked against the story so far, and the photos of one
sitting come shortly after each other.

### FOLLOW-002 What happened before
When it has story notes written, the core server shall pass the notes of the
reading sessions that come before (FOLLOW-008), without those of a page or a
quote that the passage holds, and no summary.
Rationale: a child's mistake is no part of the story, and a model leaves out
what it is told already.

### FOLLOW-004 Notes match the photos
If the pages of a reading session change while its story notes are written,
then the core server shall not store that answer.
Rationale: the answer is of other photos than those that give the passage.

### FOLLOW-005 No pages, no notes
If a reading session has no readable page left, then the core server shall
remove its story notes.
Rationale: notes of removed pages say what nobody can check.

### FOLLOW-006 Failed notes are tried again
If the assessment worker gives no usable story notes, then the core server
shall try again after a wait that grows.
Rationale: an outage loses no reading session and does not flood the worker.

### FOLLOW-011 The whole answer is kept
When the assessment worker answers with story notes, the core server shall
store all notes of that answer, also those without their quote in the passage,
with the model and the version of the instructions.
Rationale: a person can inspect what a model wrote when a check later goes
wrong.

### BOOK-003 A book is found in the catalogue
When a reader or a parent searches with a title, an author, both, or an ISBN,
the core server shall answer with at most five candidates per
page, up to ten pages, each with the title and, where known, the authors, the translator, the
language, the page counts and the cover, and say whether a next page exists.
Rationale: nobody has to copy the properties of a book by hand, and a book that
is not among the first candidates can still be found.

### BOOK-010 A book is read from a photo
When a reader or a parent sends a photo of a book, the core server shall
answer with the title, the author, the translator, the ISBN and the language
that the LLM reads in it, where it reads them.
Rationale: nobody has to type a title or an ISBN off a cover.

### BOOK-011 A book is read from a search text
When a reader or a parent sends a search text, the core server shall answer
with the title and the author that the LLM reads in it.
Rationale: a text that mixes a title and an author still finds the book.

### BOOK-012 An empty recognition starts no search
If the LLM names no title and no ISBN, then the core server shall answer with
the code `book_not_recognised`.
Rationale: an empty recognition starts no search.

### BOOK-005 A book keeps the cover that it is added with
When a book is added with the cover of a candidate, or with that of a book that
the account sees, the core server shall store the cover in the same unit of work
as the book. If that cover is not to be had, then the core server shall add the
book without a cover.
Rationale: a stored cover depends neither on the catalogue nor on another book,
and a missing picture stops nobody from adding a book.

### BOOK-016 Whose books an account sees and reads
The core server shall show a book and list it only to an account that it belongs
to, apart from what a parent is told of the reading of a reader (ACC-012), give
its cover only to such an account and to a parent, and record a new reading
session or a finish of it only for such an account.
Rationale: what a person reads is theirs, and the books of others are of no use
to them. A parent knows by its cover which book a reader reads.

### BOOK-017 A book can be deleted while little is read in it
When an account deletes one of its books, the core server shall delete what it
holds of the book for that account. If the reading sessions to delete hold more
than 10 handed-in ones, or more than 30 minutes of reading time, then it shall
refuse with `book_read_too_much`.
Rationale: a wrong or accidental entry can be removed, and a reading history of
some size is not lost by a tap.

### STAT-004 Statistics of each reading session
When an account asks for its statistics over time, the core server shall answer
with its 1000 newest handed-in reading sessions in the order of their starts,
each with its day, its book, its language, whether it starts the book, and the
statistics that it has.
Rationale: the app averages over a number that the reader changes, so it needs
each value. The bound keeps the answer small and holds more than a year.

### STAT-012 The days read of an account
When an account asks for its days read, the core server shall answer with the
newest 400, the oldest first, each with the full minutes of each reading session
on it (SES-019) added up, those of ended reading intervals that are not handed
in included (SES-020).
Rationale: reading counts for its day at once. The bound keeps the answer small
and holds more than a year.

### STAT-005 A reading session without a day in the statistics
If a reading session holds no day (SES-015), then the core server shall give the
date of its start in UTC as its day in the statistics over time.
Rationale: leaving it out would show weeks without reading in which the reader
read. The date is at most one day off.

### ACC-012 Who sees the reading of a reader
The core server shall tell the reading of a reader only to a parent, from the
facts of that reader, and change nothing. It shall refuse any other account with
`not_a_parent`, an unknown account that is asked about with `account_not_found`,
and one that is not a reader's with `account_not_a_reader`.
Rationale: a parent follows how a child reads. What another parent reads is
theirs, and a reader learns nothing about which accounts exist.

### STAT-013 The reading overview of a reader
When a parent asks for the reading of a reader (ACC-012), the core server shall
answer with the days read (STAT-012), the streak (STREAK-001), and the book of the
reading session that started last, handed in or not, with the last page of its
bookmark (SES-009) and whether it is finished (SES-012).
Rationale: a parent sees the numbers that the reader sees. Only the reader's
device knows the current book, and the book read last is the nearest to it.

### STAT-014 The statistics over time of a reader
When a parent asks for the statistics over time of a reader (ACC-012), the core
server shall answer with those that the reader gets (STAT-004), and with the title
of each book in them.
Rationale: both look at the same graphs. The device of a parent does not hold the
books of a reader, and a graph names the books that start in it.

### STAT-015 The reading sessions of a reader
When a parent asks for the reading sessions of a reader (ACC-012), also of one book, the
core server shall answer 50 a page, the newest first, each with its book, day (STAT-005),
start and reading time (SES-020), whether it is handed in, and once handed in any points,
understanding, pages, reading speed, right inferential answers and unknown words.
Rationale: a parent sees which day and which reading session went how. The bound keeps
the answer small.

### STAT-018 The books of a reader
When a parent asks for the books of a reader (ACC-012), the core server shall answer with
each book of that reader, the one read last first, with the last page of its bookmark
(SES-009), when it was finished (SES-012), the statistics of its latest reading (SES-016),
its figures (STAT-016) and the usual ones (STAT-017).
Rationale: a parent sees where a reader is in each book and how it goes, in the numbers
that the reader sees.

### SES-021 A reading session of a reader
When a parent asks for a handed-in reading session of a reader (ACC-012), the core server shall
give what that reader gets of it, with its book, day (STAT-005) and the unknown words named in it,
store nothing and ask no model. It shall answer one not handed in, or not of that reader, as one
that does not exist.
Rationale: a parent sees where a child struggled, in the numbers and texts that the child sees.
That a parent looks changes nothing and costs nothing.

### WORD-005 Each unknown word is explained and asked
When a reading session is assessed, the core server shall store for each of its
unknown words that the passage holds, or that has a near match there (WORD-012),
an explanation and one word question, where the assessment worker gives them with
a quote of the passage that holds the word.
Rationale: a word means what its sentence makes of it. A missing one makes no
answer unusable, because the other questions do not depend on it.

### WORD-017 A word that the passage lacks is explained in general
When a reading session is assessed, the core server shall store for each of its
unknown words that the passage does not hold and that has no near match there a
general explanation and one word question without a quote, where the assessment
worker gives them.
Rationale: a page without a photo or a word that was read wrongly costs no
explanation, and only a word with a question can be learned (WORD-003).

### WORD-018 The dictionary is asked before the model
Where the instance has a dictionary that covers the language of the book, the
core server shall look up the unknown words of a reading session that PRIV-010
lets leave the instance before it has them assessed, and send what the dictionary
says of them to the assessment worker.
Rationale: a model explains a rare word wrongly without a sign of it, and a
dictionary does not know the sentence.

### WORD-019 An outage of the dictionary costs no explanation
If the dictionary gives no usable answer within 10 seconds, then the core server
shall have the reading session assessed without it, and ask it no second time in
that attempt.
Rationale: the entry is a help. A repeated request would add to the load of a
service that is out of order.

### WORD-020 A word is looked up once
While an answer of the dictionary about an unknown word is less than 90 days old,
the core server shall take it for every reader, also where the dictionary does
not hold the word, and look that word up no more. A base form that an entry names
is asked for with each form that is looked up.
Rationale: fewer words leave the instance, and the service asks its clients to
keep an answer. A dictionary that is corrected is read again.

### WORD-006 Suggested words
When a reader asks for word suggestions, the core server shall answer with the
underlined words and at most eight hard words of the passage that are not
learned, and with no hard word while the assessment worker gives none.
Rationale: a suggestion is a help. Typing a word needs no model.

### WORD-007 Underlines are looked for beside the page reading
Where the search for underlines is on and a reading session holds the goal
vocabulary, the core server shall have the underlines of a photo read while its
pages are read, store with the scan the words that its pages hold, and store the
pages also when no underline is answered.
Rationale: the photo is there only once. The pages are read as without the
search. The search ends after a fixed time, so a photo waits for its underlines
at most that long.

### WORD-008 A reader's collection
When an account asks for its unknown words, the core server shall answer with
each of its words once, the one named last first, 100 at a time, with its newest
explanation of a sentence, else its newest general one, whether it is learned,
and the number of all and of the learned words.
Rationale: a year of words does not fit one answer. A sentence tells more than a
general meaning. An account sees its own words only.

### WORD-011 Word questions only where they can be shown
The core server shall ask a word again in a reading session only where its
hand-in told that the reader looked for words.
Rationale: an older copy of the app shows no word question, and its findings and
retelling would wait for an answer that cannot come.

### WORD-013 A near match is the word of the book
When the core server stores an explanation of a near match, the core server shall
store with it the word as the book prints it, show and count the unknown word as
that one, and ask one word question about it in that reading session.
Rationale: the question and its sentence show the word of the book, and one word
is one entry of the collection. An earlier question would follow the explanation
too closely (WORD-003). What the reader typed stays stored.

### CHAL-010 The challenge of a day
When a device asks for the challenge of a day, the core server shall answer with
the reader's offered, running or met challenge, make at most one offer on a day
where one is due (CHAL-003), and else answer that there is none.
Rationale: only a device that asks can show an offer. Two devices of a reader
meet the same one.

### CHAL-011 A postponed, lapsed or missed challenge is not told
While a challenge without an acceptance was postponed on the day asked for or is
past its seventh day, or a challenge was skipped or ended without being met, the
core server shall answer a request for the day and an answer to the offer without
it.
Rationale: nobody is reminded of what they did not do. A postponed offer returns
on the next day while it still stands.

### CHAL-012 A challenge belongs to its reader
If an account answers a challenge of another account, then the core server shall
answer as for a challenge that does not exist. It shall tell the questions of a
challenge only once it was accepted.
Rationale: an identifier gives no access. Questions that show before the reader
says yes are no choice.

### CHAL-013 The date of a device that is wrong
If the day that a device gives lies more than one day from the date of the core
server in UTC, then the core server shall make no offer, and record an answer
with the moment and the date of the core server.
Rationale: a time zone moves a date by one day at most. A wrong clock would end a
challenge at once or keep the next one away for years.

### CHAL-014 A challenge in a book that the account does not read
If a book does not belong to the account (BOOK-016), then the core server shall
make no challenge of a reading speed in it, and answer without one that was made.
Rationale: a deleted book takes its reading sessions along (BOOK-017), and in a
book of another account the reader cannot start, so the challenge cannot be met.

### THEME-005 The themes of an account
When an account asks for its themes, the core server shall answer with its
balance and with each further theme, whether the account owns it, and its price
or its condition with how far the account is.
Rationale: a reader sees what a theme takes. An account sees only its own.

### THEME-006 A purchase that is refused
If an account buys a theme that it owns, that has no price or another one than
the account confirmed, or that costs more than its balance, then the core server
shall refuse it and record nothing. It shall store one purchase of an account at
a time.
Rationale: a reader pays what they agreed to, once. Two devices together never
spend more than the balance.

### THEME-007 Only an owned theme is chosen
If an account chooses a theme that it does not own, then the core server shall
refuse it with `theme_not_owned`. It shall keep a chosen theme until the account
chooses another.
Rationale: a theme is worth saving for only while it has to be bought or earned.
Colours do not change by themselves when a deleted book lowers what the reader
reached.

### THEME-008 A theme changes nothing but colours
The core server shall give an account the same questions, scores, streak,
statistics and challenges whatever themes it bought or chose, and lower only the
balance by the price.
Rationale: dog-ears buy looks. What a reader is asked and what is measured stay
the same for every reader.

### SYS-001 No request for a core server without its database
While the database gives no answer, the core server shall answer a request
for its readiness with status 503 and the code `database_unreachable`.
Rationale: Kubernetes sends requests only to an instance that can serve
them, and restarts none for an outage that a restart does not repair.
