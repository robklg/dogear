# Screens

The screens of the browser app. `App` shows one screen at a time, the one
that `src/logic` chooses.

## Requirements

### SCREEN-001 The focus follows the screen
When the screen changes, the browser app shall focus the level-one heading of
the new screen.
Rationale: a reader who uses a keyboard or a screen reader continues at the
top of the new screen.

### SCREEN-002 An outage does not stop a reading session
While the core server is unreachable, the browser app shall let a reader
start reading a book on the device, stop, write the summary and submit it.
Rationale: an outage costs a reader no reading time and no typed text
(DEVICE-001, DEVICE-003, DEVICE-010).

### SCREEN-003 A waiting write is told
While a write of a reading session waits on the device after a failed attempt,
the browser app shall say in a live region whether the core server cannot be
reached or cannot save it yet, that the reading is safe on the device and that
the app keeps trying.
Rationale: a reader who cannot tell whether the work is safe writes it again,
starts again or keeps the page open in doubt.

### SCREEN-004 A rejection is told until it is dismissed
If the core server refuses a write for good, then the browser app shall show
the message of the rejection code in a live region until the reader dismisses
it or the refusal is settled, and keep the reading session when it is
dismissed.
Rationale: a refused write is not recorded, and only the reader can act on
it.

### SCREEN-005 An unanswered form keeps its values
If the core server does not answer a sign-in or the addition of a book, then
the browser app shall keep the values of the form and say that the core
server is unreachable.
Rationale: the addition of a book is not idempotent, so the browser app
sends it once. The reader sends it again without typing again.

### SCREEN-006 A candidate fills the form
When a reader or a parent chooses a candidate, the browser app shall fill the
form to add a book with what the catalogue knows, keep what the person typed
for the rest, and let every value be changed.
Rationale: only the reader can see how an edition differs from their book.

### SCREEN-007 A book shows its cover
Where a book of the household is shown other than as a spine, the browser app
shall show its cover, or a plain cover with its title where it has none or the
picture does not load.
Rationale: a child recognises a book by its cover sooner than by its title.

### SCREEN-008 The reading screen asks nothing
While the timer of a reading session runs, the browser app shall show the book,
the elapsed reading time, one sentence that the time keeps counting, the actions
to stop and to pause, and the button of the camera with the number of photos
taken (SCAN-057), in the dark theme with no app bar.
Rationale: a reader puts the phone down, and nothing calls them back to it.

### SCREEN-009 Back keeps what was typed
When a person returns to a screen with Back, the browser app shall show the
values typed on it.
Rationale: a reader who goes back to check something does not type it again.

### SCREEN-010 The books screen offers the current book
While the account has books, the books screen shall show the current book large,
with one action on the cover and the primary action that opens its book screen,
and every other book as a spine on a shelf that makes its book current and tells
whether it has an unfinished reading session.
Rationale: a reader gets to the book they read last with one tap, and no tap on the
books screen starts a timer.

### SCREEN-035 A book opens on its book screen
When a reader opens a book, the browser app shall show its book screen, with
the action to start reading and, where the book has a bookmark, where the reader
is, when they last read and the retelling.
Rationale: a reader who comes back after some days knows again where they
were, and every book has one place for what is done with it.

### SCREEN-036 A retelling holds up nobody
While a retelling is awaited or missing, the book screen shall offer to start
reading as it does with one.
Rationale: reading never waits for a model.

### SCREEN-011 Reduced motion moves nothing
While the device asks for reduced motion, the browser app shall show each change of
screen and of the current book without motion.
Rationale: motion can make a person unwell, and the setting of the device is how
they say so.

### SCREEN-012 The account screen sets the book languages
The account screen shall show the book languages of the account by name, and
let a language be added and any but the last be removed.
Rationale: the forms of the browser app offer the languages that a reader
reads.

### SCREEN-013 The add-book form offers the book languages
The add-book form shall offer the book languages of the account, start at the
first, and also offer the language of a chosen candidate.
Rationale: a reader picks the language of a book among the languages they
read, and a book of another language can still be added.

### SCREEN-014 The language of the app is the book language of a new account
While an account has no book languages, the browser app shall use the language
of the app as its one book language.
Rationale: the forms offer a language also while an account has set none.

### SCREEN-033 The app speaks the language of the account
While an account is signed in, or is the last one on the device and not yet
confirmed, the browser app shall show its text in the app language of that
account, and else in that of the browser.
Rationale: a reader reads the app in the language they chose, on every device,
and the sign-in screen is for whoever holds the device.

### SCREEN-034 The app language is a choice
The account screen shall offer the languages of the app, each in its own name,
and the language of the device. The settings screen of a reader shall offer them
as SCREEN-099 says.
Rationale: a person who cannot read the current language finds theirs by its own
name, and a parent sets up the app for a reader.

### SCREEN-098 The household is one step away
Where the signed-in account is a parent, while the app bar offers the account,
the browser app shall offer the household screen in the app bar.
Rationale: a parent reaches the readers from every screen, and the books screen
stays about their own books.

### SCREEN-015 The household screen lists the accounts
Where the signed-in account is a parent, the household screen shall list every
account of the household by name and role, with the way to the screen of each
reader, and none for a parent.
Rationale: a parent looks at one reader at a time. The reading and the settings
of another parent are theirs.

### SCREEN-099 The languages of a reader are changed after a step
The settings screen of a reader, one step from the screen of that reader, shall
show the app language and the book languages of the reader as text, with a note
that the reader can change them, and offer them for change only after the parent
chose to edit.
Rationale: a reader decides about their own account. A step before the change
keeps a parent from overriding a choice in passing.

### SCREEN-016 The find-book screen picks the language of the search
The find-book screen shall offer chips under the search field: "Any language"
and one flag, named by its language, for each book language of the account.
It shall start at the choice the device kept and search again when a chip is
chosen.
Rationale: a reader reads a book in one language.

### SCREEN-017 Authors narrow the search
The find-book screen shall offer the authors of the candidates as chips, and a
chosen chip shall search again for that author only.
Rationale: a common title gives many books, and the author tells them apart.

### SCREEN-018 The next page loads at the end of the list
When the list of candidates is scrolled to its end and a next page exists, the
find-book screen shall load the next page and add it to the list.
Rationale: a book that is not among the first candidates can still be found.

### SCREEN-019 A photo fills the search
While the camera is open, the find-book screen shall show only its picture
above the primary action "Take photo", and a tap on either shall take a photo
and search with what it reads, the ISBN first. Where the
camera is missing or refused, the screen shall offer the choice of a photo of
the device.
Rationale: nobody has to type a title off a cover, and the way to take the
photo is in sight.

### SCREEN-020 A search that finds nothing is split
When a typed search finds nothing, the find-book screen shall search once more
with the title and the author that the core server reads in the text.
Rationale: a text that mixes a title and an author still finds the book.

### SCREEN-021 A search that finds nothing offers the typed form
When a photo, or a typed text that was split, finds no candidate, the
find-book screen shall offer to type the book, with the title, the author and
the language that were read.
Rationale: nobody types again what the app already read.

### SCREEN-022 The ISBN comes first
When a recognition gives an ISBN and a title, the find-book screen shall show
the candidates of the ISBN first and those of the title after them.
Rationale: one catalogue record per ISBN can be poor, and the copy may be
among the others.

### SCREEN-023 A search survives an app switch
When the find-book screen opens for the account that searched within the last
24 hours, the find-book screen shall show that search and its candidates.
Rationale: a phone reloads a home-screen app after an app switch.

### SCREEN-024 A cover can be enlarged
When a person taps the cover of a candidate, the find-book screen shall show
that cover across the screen.
Rationale: a cover is how a person recognises a copy.

### SCREEN-025 What waits can be sent now
While a write, a removal or a photo that another attempt can deliver waits on
the device, the browser app shall offer to send it now, for a photo or a removal
not on the reading screen.
Rationale: a reader who knows that the connection is back does not wait for
the next retry. A photo calls nobody back from the book (SCAN-059).

### SCREEN-026 The room for a summary is shown
While a summary is near or past the longest that the core server takes, the
summary screen shall show how many characters are left or too many, and it
shall hand in only a summary that is within that length and, except by
SCREEN-031 and SCREEN-106, not blank.
Rationale: a reader learns of the limit while they write, and no text is cut
off.

### SCREEN-027 Unsaved reading sessions are listed
While a reading session waits after a failed attempt or is refused, the books
screen shall list it with its book, reading time, summary and the reason, and
for a refused one offer to send it again, or to change its summary, where that
helps, and to discard it after a warning.
Rationale: a reader sees that a reading session is not lost, and can go on
with one that is stuck.

### SCREEN-028 The books show before the sign-in is confirmed
While the core server has not said who is signed in, the browser app shall
show the screens of the account that signed in last, with the books on the
device, and say when the core server cannot be reached.
Rationale: a reader who opens the app without a connection can start reading,
and knows why a new book does not come.

### SCREEN-029 A reader can finish later
While the timer of an unfinished reading session stands, the browser app shall
offer, apart from the open camera of SCAN-057, to finish it later, which shows
the books and keeps its photos and text.
Rationale: a reader who cannot finish now is not stuck, and loses nothing.

### SCREEN-030 An unfinished reading session is offered
While the current book has an unfinished reading session, the book screen shall
offer, in place of a start, only to go on with it where the reader left it, to
read on in it at once where its timer stands, or to discard it after a warning
and start a new one.
Rationale: a reading session is finished or given up by the choice of the
reader, and never by accident.

### SCREEN-031 A summary is asked as practice
Where a reading session does not hold the goal comprehension, or the tier of
the account is starter, and no summary of it was skipped, the summary screen
shall ask no summary, hand in without one while there is no text, and show text
that the device already holds, to hand in as a summary or to clear.
Rationale: a summary is practice for a goal, and writing is a lot to ask of
some readers. Text that a reader wrote is not lost.

### SCREEN-106 A summary can be skipped
Where a summary is asked of a reader of the tier explorer, the summary screen
shall offer to skip it, say that a skipped summary earns no points, go on at
once without a confirmation, and keep the text typed so far.
Rationale: a summary is much to ask after some reading sessions. A reader who
writes one earns more than one who does not, and a reader decides that with the
cost in sight.

### SCREEN-107 A skip can be taken back
While no question of a reading session with a skipped summary has an answer, or
its typed text remains, the browser app shall lead back to its summary screen
from its submitted and book screens. An answer on the device drops that text.
It says until when only before any answer, beside its own questions.
Rationale: a reader who skips too soon can still write, whatever they read next
and whatever tier a parent gives them meanwhile. They know what an answer ends
before they give it.

### SCREEN-100 The reading of a reader at a glance
The screen of a reader shall show, under the way to their settings, the reading
time of today or that none is saved, the streak while it stands (STREAK-002), the
days read and reading time of this week (STAT-008), and the book read last with its
page or finish, or that these are none, awaited or out of reach.
Rationale: a parent sees at once whether a child reads regularly. These are
figures: what they mean for this child is the parent's to judge.

### SCREEN-101 The graphs of a reader
The graphs of a reader, one step from the screen of that reader, shall show the
weeks first, then those of the skills as the statistics screen does (SCREEN-065 to
SCREEN-070), in words about the reader, or that they are empty, awaited or out of
reach. The device shall keep neither them nor the reading overview.
Rationale: a parent sees first whether the child keeps reading, and then how the
reading goes. A sentence that says "you" would speak of the parent. What a child
reads stays off the devices of others.

### SCREEN-103 The days of a reader
The screen of a reader shall list the days of the last two weeks with a reading
session, newest first, with the book, start, reading time, understanding and
points of each, or that these are none, awaited or out of reach. It shall mark
one not handed in and show earlier days on request. The device shall keep none.
Rationale: a parent sees which day and which reading session went how. The newest
stand first, and older ones stay a step away.

### SCREEN-104 The books of a reader
The books of a reader, one step from that reader's screen, shall each show cover,
page or finish, statistics (STAT-018) and figures beside the usual ones
(STAT-017), mark a missing one, judge nothing and lead to its reading sessions.
It shall tell when they are none, awaited or out of reach. The device shall keep
none.
Rationale: a parent sees how a reader gets on with a book. What the figures mean
for this child is the parent's to judge.

### SCREEN-105 One reading session of a reader
When a parent opens a handed-in reading session from its row, the browser app shall show its book,
day, reading time, score with parts, summary, findings, questions with options, the chosen and the
right one and quote, and unknown words with explanations, or that it is awaited or out of reach,
change and judge nothing, and keep none of it.
Rationale: a parent who sees that a reading session was a struggle finds out where. What it means
for this child is the parent's to judge.

### SCREEN-102 A reader knows what a parent sees
Where the signed-in account is that of a reader, the account screen shall say that a parent can see
how much and how well they read, and their summaries and answers.
Rationale: nobody is looked at without knowing it.

### SCREEN-032 A parent sets the tier
The settings screen of a reader shall offer the birth date and, with or without
one, each tier and the tier by age, with the name of the tier that it gives.
Rationale: an age is only the default, and a parent knows what suits a reader.
Only a parent can set them.

### SCREEN-037 Questions after a reading session
When questions arrive, the browser app shall offer them one at a time, and
after each answer show the right one,
and its page and its quote where it has them.
Rationale: a reader learns at once what the book says, and finds the place.

### SCREEN-038 Questions hold up nobody
While questions are awaited or open, the browser app shall let the reader go
on.
Rationale: reading never waits for a model.

### SCREEN-039 Score at the book
The book screen shall show the score of the last reading session, where it has
one, and offer its open questions.
Rationale: a reader who left before the questions came finds both again.

### SCREEN-058 A score is shown with its parts
Where the core server tells the score of a reading session, the browser app
shall show it with the points of each part on the screen of the submitted
reading session and at the end of the questions, and say so where the limit of
the day cut a part.
Rationale: a reader sees which effort earned what, and does not take the limit
for a fault.

### SCREEN-059 A reading session without a score
Where the core server tells no score of a reading session, the browser app
shall show none, and everything else of it.
Rationale: a zero would say that the reading was worth nothing.

### SCREEN-060 The books screen shows the balance
While the balance that the browser app knows is above zero, the books screen
shall show it.
Rationale: a reader sees what they earned grow each time they open the app.

### SCREEN-061 The books screen shows the streak
While a streak stands (STREAK-002), the books screen shall show its number of
days, and else nothing about it.
Rationale: a reader sees it grow each time they open the app, and a missed day
is no fault.

### SCREEN-062 A streak is told after the reading session
While the last day on which a submitted reading session was read is the last day
of a streak that stands, the screen of the submitted reading session shall show
the number of days of the streak.
Rationale: a reader sees that today counts at the moment they made it count.

### SCREEN-063 The statistics are one step away
While the app bar offers the account and no onboarding is on the screen, the
browser app shall offer the statistics screen in the app bar.
Rationale: a reader finds their progress from every screen, and the books
screen stays about books.

### SCREEN-064 The goals decide which graphs stand in front
While the browser app knows a handed-in reading session of the account in the
last 52 weeks, the statistics screen shall show first the graph of each skill
that is a goal of the account and has a graph, then the weeks, then the graphs
of the other skills, that of the words learned only once a word is learned.
Rationale: a reader sees first what they chose to improve, and can look at the
rest.

### SCREEN-065 Every reader sees their weeks
While the browser app knows a day read of the account in the last 52 weeks, the
statistics screen shall show the days read and the reading time of this week and
of each of those weeks.
Rationale: reading is worth seeing for every reader, whatever their goals, and
before the hand-in.

### SCREEN-066 The reading speed is drawn with the understanding
The statistics screen shall draw the understanding under the reading speed, on
the same time axis.
Rationale: a reader sees whether both move. Reading faster is progress only
while the understanding stays.

### SCREEN-067 A book starts at a mark
Where a book starts within a graph of a skill, the statistics screen shall
draw a mark, and list the title and the day of each mark.
Rationale: a new book is often the reason why a line moves.

### SCREEN-068 A graph says what it can tell
The statistics screen shall say for each line of a graph of averages whether it changed
(STAT-007), that no change is clear, or how many reading sessions it needs
before it can tell.
Rationale: a reader does not take an up or a down for progress or for a fault
of theirs.

### SCREEN-069 A graph for each book language
Where the reading sessions of the year are in more than one language, the
statistics screen shall let the reader choose the language of the graphs of
the skills.
Rationale: a reader reads one language faster than another, so an average of
both moves with the choice of the book.

### SCREEN-070 A graph can be heard
The browser app shall give each graph a name for assistive technology that
tells what it shows, its first and last day, and the values at its start and
its end or, for weeks, the highest and that of this week.
Rationale: a reader who does not see the line gets what it says.

### SCREEN-071 No graph without a day read
While the browser app knows no day read of the account in the last 52 weeks, the
statistics screen shall show no graph and say that reading a book fills it, that
the graphs are awaited, or that the core server is out of reach.
Rationale: empty graphs look like a fault. The reader sees what the screen
waits for.

### SCREEN-040 A time can be made shorter
The browser app shall let the reader change the reading time of a reading
session that they handed in, up to the minutes of its timer.
Rationale: a reader who put the book down and left the timer running knows how
long they read.

### SCREEN-041 A long timer is asked about
Where the core server took the likely reading time, the browser app shall ask
the reader for theirs, after the hand-in and at the book, and let them go on
without an answer.
Rationale: only the reader knows whether they read that long, and reading
never waits for an answer.

### SCREEN-042 A book is deleted after a warning
The book screen shall offer to delete the book, delete it only after a warning
that names what is lost, and say why when the core server refuses.
Rationale: a deletion cannot be undone.

### SCREEN-043 The book screen tells the book progress
While the core server has answered with a book progress that holds a reading
session, the book screen shall show its statistics, each as a number with its
name. `web/src/logic/statistics.ts` lists which.
Rationale: a reader sees what they put into the book. The statistics wait for
the core server, and reading never waits for them.

### SCREEN-044 A book is finished after a question
While a book is not finished, the book screen and the screen of a
submitted reading session shall offer to record it as finished, and record it
only after a question.
Rationale: a finish removes the bookmark, so a tap by mistake costs the reader
their place.

### SCREEN-045 A finish far short of the pages is questioned
If a reader says that they finished a book while the pages of its book progress
are fewer than three quarters of its page count, then the browser app shall
name both numbers in the question and take either answer.
Rationale: a reader may have read without photos, and only they know. The
numbers show a tap on the wrong book.

### SCREEN-046 A spine tells its book
The browser app shall draw a spine in the main colour of the cover, or in a colour
derived from the title where the book has no cover or its picture does not load, as
thick as the page count tells, with the title along it at a contrast of 7:1 or more.
Rationale: a reader finds a book on the shelf by its colour, its size and its title.

### SCREEN-047 The chosen book moves to the place of the current book
When a reader chooses a spine, the books screen shall move its book from the shelf to
the place of the current book, bring that place into view and move the earlier current
book to its shelf.
Rationale: a reader sees which book the primary action opens.

### SCREEN-048 Finished books have a shelf of their own
While the browser app knows finished books of the reader other than the current book,
the books screen shall show them on a shelf of their own, the one finished last first,
each with the statistics of its reading sessions (SES-013).
`web/src/logic/statistics.ts` lists which.
Rationale: a reader sees what they have read, and finds the books that they still read
apart from it.

### SCREEN-049 A reader without a goal gets the onboarding
When the core server confirms the sign-in of a reader without a goal, the
browser app shall take them through each setting of the account screen, one at
a time, with its present value or its default, to keep or to change.
Rationale: a reader starts with an app that is set up for them, and has chosen
what they want to improve.

### SCREEN-050 One list of settings
The account screen and the onboarding shall show each setting of
`web/src/logic/settings.ts`, in its order.
Rationale: a new setting reaches both, and the goals stand last, because a
reader with a goal has seen the others.

### SCREEN-051 The onboarding can be finished later
If a choice in the onboarding is not saved while the reader has no goal, then
the browser app shall offer to finish it later, and show the onboarding again
when the app is next opened.
Rationale: a lost connection keeps no reader from reading.

### SCREEN-052 A reading session comes before the onboarding
While a reading session is on the screen, the browser app shall show no
onboarding.
Rationale: nothing stands between a reader and the reading session they are
in.

### SCREEN-053 The goals are a choice
The account screen shall offer each skill as a goal, in words that say what
the reader gets better at, and save each choice at once.
Rationale: a reader can choose again at any moment, and "comprehension" says
little to a child.

### SCREEN-054 The app shows the theme of the account
While an account is signed in, or is the last one on the device and not yet
confirmed, the browser app shall show its screens in the theme of that
account, and else in that of the device.
Rationale: a reader sees the app as they chose it, on every device and without
a connection.

### SCREEN-055 The theme is a choice
The account screen shall offer the theme of the device and each theme that the
account owns.
Rationale: a device follows one person or the time of day, and several readers
share it. The themes screen shows the other themes.

### SCREEN-083 The themes screen shows each theme in its colours
The themes screen shall show the balance and each further theme in its own
colours, with its price or its condition, how far the reader is, and whether it
is owned or chosen.
Rationale: a reader sees what they save or read for before they have it.

### SCREEN-084 The balance leads to the themes
While the books screen shows the balance (SCREEN-060), the books screen shall
lead from it to the themes screen. While no onboarding is open, the account
screen shall lead to the themes screen from the setting of the theme, whatever
the balance.
Rationale: a reader who sees their dog-ears finds what they are for, and no line
is added to the books screen. One who has none still finds what they can save or
read for.

### SCREEN-085 A purchase is confirmed
When a reader chooses to buy a theme, the browser app shall ask first, with the
price and what is left of the balance, and offer the purchase only while the
balance covers it.
Rationale: a purchase cannot be undone, and weeks of reading are in it.

### SCREEN-086 Every theme can be read
The browser app shall keep in each theme a contrast of 7:1 between a text and
its background, and of 3:1 between a line or the focus and the paper.
Rationale: a reader who cannot read the app in the colours they saved for has
lost both.

### SCREEN-056 What a summary lacks is shown
Where the core server tells findings about a summary, the browser app shall
show them with their quotes at the end of the questions and with the summary.
Rationale: a reader learns from their own text, beside the sentence of the
book.

### SCREEN-057 An inferential question says so
While an inferential question is shown, the browser app shall say that the
book does not state the answer.
Rationale: a reader who searches for the sentence would think that they missed
it.

### SCREEN-072 Unknown words are named after the photos
Where a reading session holds the goal vocabulary, the browser app shall let
the reader name up to five unknown words between the photos and the hand-in,
typed or selected, with the underlined words selected already, and let them go
on at any moment.
Rationale: the reader has the book at hand and still knows where they stopped.
Nobody waits for a suggestion.

### SCREEN-073 A word question explains its word
When a word question has its answer, the browser app shall show the sentence
that holds the word where there is one, where an explanation is stored the word
with that explanation unchanged below it, and for a word of an earlier reading
session the title of its book where that book is stored.
Rationale: before the answer the explanation would give it away. It is a whole
text, so nothing introduces it. A sentence of another book needs its name. A
deleted book takes its words along, and the question stays.

### SCREEN-074 The collection is one step away
The browser app shall show a reader their unknown words with explanation and
whether each is learned, offered in the app bar where the account has the goal
vocabulary and no onboarding is on the screen, and on the statistics screen.
Rationale: a reader finds a word again from every screen, and the books screen
stays about books.

### SCREEN-075 The words learned have their own sentence
The statistics screen shall say under the words learned how many were learned
in the last 52 weeks and, while there is none, that a word is learned when the
reader knows it in a later reading session.
Rationale: a count has no noise to tell a change from.

### SCREEN-076 An explanation is promised only from a photo
While a reading session has no photo, the screen for unknown words shall say
that the app keeps the words and can explain a word only from a photo of the
pages.
Rationale: without a page nothing tells what a word means there, and the book
is still at hand for a photo.

### SCREEN-095 A general explanation says so
Where an explanation has no sentence of the book, the browser app shall say
below it that the app did not find the word on the pages and that this is its
general meaning.
Rationale: the word can mean something else in the book, and the reader can look
there.

### SCREEN-077 An offered challenge says what it is
The browser app shall show an offered challenge with what it asks, what the
reader mostly does where that is told, what it earns, its last day, that skipping
it costs nothing, and the answers accept, postpone and skip, on its last day
without postpone.
Rationale: a reader decides with everything in view, and no answer looks like a
failure. A postponed offer would not return after its last day.

### SCREEN-078 The books screen leads to a challenge
While a challenge is offered, runs, or is met and not yet opened, the books screen
shall lead to it with one quiet line, except to a check of words whose questions
all have an answer and that is not met.
Rationale: the reader finds it before they start to read, and the current book
stays the first thing to do. A line that leads to nothing to do would remind them
of a miss.

### SCREEN-079 A speed is named before reading
While a challenge of a reading speed runs, the book screen of its book shall name
it above the action to start.
Rationale: nothing shows on the reading screen (SCREEN-008), so the reader needs
to know it before.

### SCREEN-080 A challenge is told after a reading session
While a challenge of a reading speed or of a reading time runs, or is met and not
yet opened, the submitted screen shall show how far it is, or that it is met, in
one line.
Rationale: the reader sees what their reading did for it. Reading does not move a
check of words. A line that names no shortage blames nobody.

### SCREEN-081 A challenge of a speed says how it counts
The browser app shall say with each challenge of a reading speed that it counts
with photos of the pages and with at least two of the three basic questions right.
Rationale: reading faster without following the story is no progress, and the
reader knows what decides.

### SCREEN-082 A check of words asks one word at a time
While a check of earlier words runs, the challenge screen shall ask its questions
one at a time, show after each stored answer what SCREEN-073 shows, and at the end
how many were right.
Rationale: the reader learns from each word, also from one they did not know.

### SCREEN-087 A finish is celebrated
When a reader confirms that they finished a book, the browser app shall show the
celebration at once, with the cover and the title of the book, before and
without an answer of the core server.
Rationale: the moment belongs to the reader and not to the connection. A reader
who finishes on the way gets it too.

### SCREEN-088 The celebration tells what the reading was
The celebration shall show the statistics of the finished book (SES-016) that
`web/src/logic/statistics.ts` lists. It shall take them and the averages of
SCREEN-089 only from an answer asked for after the last hand-in, photo and
complete pages of the book were answered, and until then say that the numbers
come.
Rationale: a reader sees what they put into the book. A number that lacks the
last reading session looks like a loss.

### SCREEN-089 The celebration tells how the goals went
Where the book has a reading session, the celebration shall tell for each goal
how it went: STAT-011 for a skill with averages, once that the app knows too
little where such a skill has none, and for the vocabulary without a learned
word that named words come back. Without a sentence, the part is absent.
Rationale: a reader sees their practice in the book they just finished, and a
short book is no failure. The words learned stand among the statistics already.

### SCREEN-090 The celebration can be seen again
While a book is finished, the book screen and the screen of a submitted reading
session of it shall lead to its celebration, with the numbers that the core
server answers then or the device keeps.
Rationale: a reader shows a finished book to somebody later, and words of it are
learned after its finish.

### SCREEN-091 The celebration moves once
When the celebration opens from the finish, the browser app shall let its folded
corners settle once, and show them still at every other time and where the
device asks for reduced motion.
Rationale: a small movement marks the moment. One that repeats takes the
attention from the book.

### SCREEN-092 A paused timer
While the timer of a reading session is paused and the camera of SCAN-057 is
closed, the reading screen shall show the book, the elapsed reading time, that the
time stands still, the actions to read on, to stop and to finish later, and the
button of the camera, in the dark theme with no app bar.
Rationale: an interruption is no reading, and its end is no new reading session.
The reader comes back to the screen that they left.

### SCREEN-093 A reader can read on
While an unfinished reading session awaits its summary, the screens of its
photos, its words and its summary shall offer to read on, which starts the timer
at once.
Rationale: a reader is asked about the text when they reach a point where that
makes sense.

### SCREEN-094 Kept photos are told
While the core server tells that it keeps photos, the browser app shall say on the
account screen for how many days and why.
Rationale: every account can take a photo that shows more than a page. A line at
each photo would stand between a reader and the book.

### SCAN-008 A reader photographs the pages read
While a reading session awaits its summary, also after the reader read on, the
browser app shall let the reader photograph pages and go on from the photos at
any moment.
Rationale: the pages tell what was read, and a reader who cannot or will not
photograph them still finishes.

### SCAN-011 The camera for pages fits one window
While the camera for pages is open on the scan screen, the browser app shall show
its picture, a thumbnail of each photo with what became of it, and the way on
together in one window.
Rationale: a reader sees that each photo was taken without scrolling.

### SCAN-012 A photo can be looked at and removed
When a reader taps a thumbnail, the browser app shall show the photo with the
numbers and the words of the pages that count from it (SCAN-046), and let the
reader remove it. A page that prints no number has the one that follows from the
page beside it.
Rationale: a reader checks a photo and takes a bad one again. A photo of two
pages that names one looks as if the other was not read.

### SCAN-021 A marked photo can be taken again
While the core server names a photo to take again, the browser app shall mark the
photo, name the page by its number where it has one, tell the reason, say so on
the summary screen beside the primary action, let the reader take it again or keep
it, and hold back no reader, apart from SCAN-054 and SCAN-056.
Rationale: only the reader knows whether they stopped reading there, and the
book is at hand only now.

### SCAN-028 A reader is told of missing pages
While the core server names missing pages and every photo has its answer, the
browser app shall show a placeholder among the photos where they are missing,
say so on the camera screen while no photo is marked and on the summary screen,
let the reader photograph them or call it fine, and hold back no reader.
Rationale: the book is at hand only now, and only the reader knows what they
read.

### SCAN-025 A photo that is not used says so
While the core server names a photo as not used, the browser app shall say on
its thumbnail that it is not used, and in its details, in place of the words
(SCAN-012), that there is a better photo.
Rationale: a reader sees that a bad photo does no harm and needs no repair.

### SCAN-041 The viewfinder shows the whole photo
While a camera of the browser app is open, the browser app shall show in the
viewfinder the whole picture that a photo would hold, uncut.
Rationale: a reader photographs only what they saw, and no text that they did not
read enters the passage.

### SCAN-042 The camera and the photos of the device
While the scan screen is shown, the browser app shall offer the camera and the
choice of one or more photos of the device, whatever the camera does, and add
chosen photos in the order in which the device gives them.
Rationale: a reader may have photographed the pages already. A camera that fails
never leaves one way only.

### SCAN-043 A camera that does not start
If the camera does not start within 10 seconds, is refused, stops by itself or
gives no picture, then the browser app shall say so and offer to open it again
beside the choice of a photo.
Rationale: a camera often fails for a moment only, and a reader with the book at
hand tries again.

### SCAN-044 The page of the start
Where the bookmark of the book is of a reading session that stopped at or before
the start of this one and has a page number, the camera for pages shall say,
while the browser app knows of no photo and no read page of the reading session,
that the reader likely started at that page.
Rationale: a reader who moved their bookmark does not remember where they
started. After the first photo they are past that page.

### SCAN-046 A photo says what it gives
While the core server tells which pages a photo gives the passage, the browser
app shall name on its thumbnail only those, and in its details also each page of
it that another photo shows better.
Rationale: the best photo is chosen for each page, so two photos of one spread
can each give one page. A thumbnail with both numbers hides that.

### SCAN-051 A region can be selected
When a reader opens a photo of pages, the browser app shall let the reader select
a region of it and turn it by quarters, and shall ask for neither before a photo
is sent.
Rationale: a photo often shows more than what was read. A question at each photo
would hold up a reader who photographs many pages.

### SCAN-052 Only the region is sent
When a reader selects a region of a photo, the browser app shall send a picture of
that region alone, turned as the reader turned it, in place of the photo.
Rationale: what the reader did not read does not enter the passage. The region is
cut on the device, so the core server needs no picture of the rest.

### SCAN-053 The replaced photo
When a region or a turned photo is read and kept, the browser app shall have the
photo that it replaces removed from the core server before it tells that the pages
are complete (ASM-013), and shall keep that photo there until then.
Rationale: a region that is refused costs the reader no page. Questions about both
photos would bring back what the reader left out.

### SCAN-054 A region is not cut off
Where the reader selected a region of a photo, the browser app shall not mark its
pages as cut off.
Rationale: the reader decided where the region ends, and a warning about it
contradicts them.

### SCAN-055 A photo is turned upright
Where the app turns photos by itself, while the core server names one orientation
other than upright for all pages with text on a photo that is not turned, accepted
or to be replaced, the browser app shall turn it once, send it, and keep the
turned photo only where its text is read and not named as turned.
Rationale: turned text loses lines and mixes their order, and the count of words
does not show it. A wrong orientation must not spoil a good photo.

### SCAN-056 A photo that does not stand upright is told
While the core server names one orientation other than upright for all pages with
text on a photo that the reader has not accepted, the browser app shall mark it to
be turned, not retaken, say so on the scan and summary screens, offer to turn or
keep it, and hold back no reader.
Rationale: the photo needs only a turn, and the words do not show that lines were
lost. What looks cut off or unreadable was judged on turned text.

### SCAN-057 The camera while reading
While a reading session is on the reading screen, the browser app shall offer the
camera for pages with one small button, and while that camera is open show in one
window its picture, the photos of the reading session on the device, and the
actions to take a photo and to close it.
Rationale: a reader who reads for long photographs the pages while they are open.
A reader who never uses it notices nothing.

### SCAN-058 The camera pauses the timer
When a reader opens the camera while the timer runs, the browser app shall pause
the timer as a pause by hand does, and let it run again when the reader closes
the camera. A timer that was paused before shall stay paused.
Rationale: photographing is no reading, and the reader goes on without another
tap. A pause that the reader chose ends only by their choice.

### SCAN-059 A photo is not judged while the reader reads
While the reading screen or its camera is shown, the browser app shall show of a
photo only that it was taken and, in that camera, whether its answer is awaited,
offer no details of it and tell of no missing page, apart from SCAN-060 and
SCAN-061, whatever SCAN-012, SCAN-021, SCAN-025, SCAN-028, SCAN-046 and SCAN-056
say.
Rationale: a judgement calls the reader back from the book, and that a photo is
still being read is none. The scan screen tells all of it.

### SCAN-060 A retake is asked for once while reading
While the camera of SCAN-057 is open, the browser app shall ask to retake each
photo of an earlier opening that no page could be read on or that the core server
marks, one at a time and once each, never a retake, and take a photo as a retake
only where the reader chose so.
Rationale: the book is at hand, and one question is a help where two are a
nuisance. A next page that is taken as a retake would take the place of another
page.

### SCAN-061 The likely next page
While each photo of a reading session has its answer, a page of it has a number
(SCAN-047) and the reader did not choose to take a photo again or a missing page,
the camera for pages shall name the page after the highest one as the one that
likely comes next, up to the page count of the book.
Rationale: a reader who photographs now and then does not remember where they
stopped photographing.

### SCAN-065 A photo that is being read shows it
While a photo of pages is being read, the scan screen shall say so in words on its
veiled thumbnail, in its details and to assistive technology, move nothing where
the device asks for reduced motion, and no screen shall tell its numbers, its
words or a mark of it, whatever SCAN-012, SCAN-021, SCAN-025, SCAN-046 and
SCAN-056 say.
Rationale: a photo that looks accepted and is marked later confuses a reader. The
likely next page and the totals are of the whole reading session.

### SCAN-066 A photo that can still get a mark says so
While a photo is provisional, because its marks are not known, those of a retake
of it are not known yet, or it gives the first or last page with text while
another photo is awaited or being read, the scan screen shall show so beside what
was read, and say so in its details and accessible name.
Rationale: a part of a page is fine at the end of what was read, and a mark once
another page follows. Only the next photo tells.

## Decisions

- A recognition without an ISBN searches its title and translator as text with
  its author as the author filter, then the title with the author, and only
  when both find nothing the title and translator without the author. Reason: the catalogue has no filter for a translator,
  and a translator tells editions of one work apart.
- A live region stays in the page while it is empty. `App` renders the
  notices about reading sessions once, outside the screen, without the score
  or the questions (SCREEN-008). Reason: assistive technology announces text
  in a region it knows, and announces a filled region that enters with a
  screen once more.
- A form holds no bounds and shows the rejection of the core server, except
  for a summary (SCREEN-026). Reason: the core server holds each bound once
  (BOOK-001); a test keeps that of a summary equal.
- The device stores that the reader left the screen of the submitted reading
  session. A reload, a restart and another tab show the screen that the
  reader chose. Reason: Done means the reader is finished with the reading
  session, and a reload shows the page the reader was on.
- A chosen screen has a path in `src/logic/navigation.ts`; a sign-out, the
  onboarding and a reading session that is not left for later override it.
  Reason: Back and a reload work as on any page, and never leave a reading
  session.
- Motion marks only a new screen or current book (300 ms at most), a finish
  (once, 1.5 s at most) and a photo taken or read. Reason: nothing moves while
  a reader reads or writes (SCREEN-008).
