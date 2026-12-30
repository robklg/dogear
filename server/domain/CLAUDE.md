# Domain

Facts and the rules that hold for them, as immutable values and pure
functions.

## Requirements

### SES-001 States of a reading session
While a reading session is not completed, the core server shall hold it in the
state reading while its timer runs and in the state awaiting summary while its
timer stands, and shall complete it once.
Rationale: a reader who is interrupted reads on in the same reading session, and
what was handed in is a fact that is recorded once.

### SES-002 Moments in order
If a reading interval would stop before it started or start before the one before
it stopped, or a reading session would be handed in before its last stop, then
the core server shall refuse the moment.
Rationale: the device of the reader records the moments, its clock can be
wrong, and derived values need a reading time of zero or more.

### SES-003 A repeated request
When a stop, the reading intervals, a summary or a hand-in without a summary are
repeated with the same content, the core server shall answer with the recorded
state.
Rationale: the browser app repeats a request until the core server confirms
it, so a lost answer neither loses nor duplicates a fact.

### SES-017 Reading intervals that several devices send
When a device sends the reading intervals of a reading session that is not
completed, the core server shall record the time that lies in them or in the
recorded ones, each moment once.
Rationale: a repeat, a late older list, two devices and a core server that was
restored from a backup all end with what was read, and nothing counts twice.

### SES-018 A hand-in ends the timer
When a reading session in which a reading interval has ended is handed in while
its timer runs, the core server shall complete it without the running one.
Rationale: the timer runs on another device that nobody stopped. A refusal would
leave the reading session stuck.

### SUM-001 Bounds of a summary
The core server shall refuse a summary that is blank or longer than 4000
characters.
Rationale: an assessment needs text to judge, and a bound keeps the cost of
one assessment predictable.

### SCAN-003 Photos of a reading session
The core server shall refuse a photo of pages for a reading session in which no
reading interval has ended, and for one that has 60 recorded photos.
Rationale: a pause or a stop comes before the first photo, a photo that waited
for a connection still arrives while the reader reads on, and a bound keeps the
cost of one reading session predictable.

### SCAN-032 A page without text
When a page that was read on a photo holds no word, the core server shall store
it as a page of zero words where it is whole and clear, and else leave it out.
Rationale: a reader reads a page with only a picture too, and without it a page
would seem to be missing. A blurred page can look empty.

### FOLLOW-003 A note has its quote
The core server shall use a story note only when its quote is in the passage,
whatever the case, spacing and punctuation, with the number of the page where
the quote starts, if it has one.
Rationale: a model can write what the text does not say, and a quote that the
passage holds is proof that code can check.

### BOOK-001 Bounds of a book
The core server shall refuse a book whose title is blank or longer than 200
characters, whose author is longer than 200 characters, or whose page count
lies outside 1 to 100000.
Rationale: a reader finds a book by its title, and statistics divide by the
page count.

### BOOK-002 Language of a book
The core server shall record the language of every book as a code of ISO 639-1
in lower case.
Rationale: reading progress is followed per language, and one language has one
code.

### ACC-005 Book languages of an account
When an account sets its book languages, the core server shall store them only
as one to ten distinct codes of ISO 639-1, in the order given.
Rationale: the forms of the browser app offer the languages a reader reads, with
the most read one first.

### ACC-006 Who manages an account
If an account changes the book languages or the app language of another account,
then the core server shall refuse it with `not_a_parent` where it is not a
parent, and with `account_not_a_reader` where the other account is not that of a
reader.
Rationale: a person decides about their own account, and a parent sets up that
of a reader.

### ACC-007 Who sees the household
If an account that is not a parent asks for the accounts of the household, then
the core server shall refuse it with `not_a_parent`.
Rationale: a reader sees no other account.

### ACC-008 App language of an account
The core server shall store the app language of an account as a code of
ISO 639-1, or none.
Rationale: the choice holds on every device. Only the browser app knows which
languages it has text for, so a new translation needs no change in the core
server.

### ACC-009 Goals of an account
When an account sets its goals, the core server shall store them as one or more
distinct skills, and refuse an empty choice with `goals_empty`.
Rationale: a reader who has chosen always has a goal that the app can follow.

### ACC-010 Who sets goals and a theme
The core server shall set the goals and the theme of the signed-in account only.
Rationale: a goal is chosen by the one who wants to improve, and a theme is how
a person likes to see the app.

### ACC-011 Theme of an account
The core server shall store the theme of an account as one of its list of
themes, or none.
Rationale: the choice holds on every device, and without one each device
decides.

### SES-014 Goals of a reading session
When a reading session starts, the core server shall record the goals that the
device gives with the start, and keep them whatever the reader chooses later.
Rationale: a later goal changes nothing about what was practised, and only the
device knows which goals held for a start without a connection.

### SES-015 Day of a reading interval
When a reading interval is recorded, the core server shall record as its day the
date of its start in the time zone that the device gives with it, keep it
whatever is sent later, and take the day of the first one as that of the reading
session.
Rationale: a day ends at midnight where the reader is, and a moment in UTC does
not tell when that is.

### TIER-002 Bounds of a birth date
If a birth date lies after tomorrow or more than 120 years ago, then the core
server shall refuse it.
Rationale: the default tier and the usual reading speed follow from a birth
date. Time zones ahead of the core server reach tomorrow first.

### TIER-003 Who sets a tier
If an account that is not a parent sets a birth date or a tier, or a parent sets
one for a parent's account, then the core server shall refuse it.
Rationale: a parent knows which words and how much writing suit a reader, and
only a reader has a tier.

### SES-008 A reading session without a summary
When a reader hands in a stopped reading session without a summary, the core
server shall complete it at that moment, whatever the tier.
Rationale: the app decides who may leave out a summary. A reader can send days
later, after a birthday or a change by a parent, and a refusal would leave the
reading session stuck.

### SES-022 A summary after a hand-in without one
When a summary comes of a reading session that was handed in without one, the
core server shall record it in place of that hand-in, which it then refuses if
repeated, and change nothing else, while no question of that reading session has
an answer, and else refuse the summary with
`reading_session_not_awaiting_summary`.
Rationale: a reader who skipped the summary can change their mind. The questions
tell what happened, so a summary after their answers is no practice. The device
replaces the empty hand-in, so its late repeat says nothing new.

### SES-010 Stated reading time
The core server shall record for a handed-in reading session the reading time
that its reader states, in whole minutes, from one to those of the timer, and
replace an earlier one.
Rationale: a timer can run on after the reader has stopped, and a reader knows
when they did. More than the timer would earn points that nothing shows.

### ASM-001 Origin of an assessment
The core server shall record with every assessment the model and the rubric
version that produced it.
Rationale: assessments stay comparable when prompts or models change.

### WORD-001 Words named with the hand-in
When a reading session with the goal vocabulary is handed in with a list of
unknown words, the core server shall record that the reader looked for words,
and each word with the way in which it was named: typed, suggested or
underlined.
Rationale: an empty list says that the reader knew every word. The words are
there before the questions are made.

### WORD-002 Words never hold back a hand-in
The core server shall keep the first five different words of a hand-in that hold
a letter and have at most 60 characters, leave out the others, and refuse no
hand-in for its words.
Rationale: a reading session that cannot be handed in costs a reader more than a
word.

### QUIZ-001 Quoted questions
The core server shall use a question only when it has three different options,
one of them right, and its quote is in the passage of the reading session that
the question was written for, or it is the word question of a general
explanation (WORD-017), which has no quote.
Rationale: a model can ask about what the text does not say, and a wrong answer
points the reader to the sentence that answers it. A general explanation has no
sentence. A word that is asked again keeps its own.

### QUIZ-002 One answer
The core server shall record one answer to each question, answer a repeat with
the recorded state, and refuse another option.
Rationale: the right option is shown after an answer, and the browser app
repeats a request until the core server confirms it.

### QUIZ-005 Questions of a reading session
When a reading session is assessed, the core server shall ask three basic
questions about it and, where it holds the goal comprehension, one or two
inferential questions, whatever the tier.
Rationale: understanding compares only between equal questions, and a goal adds
its practice. Two are meant, and ASM-015 says when one is enough.

### QUIZ-006 Findings are told
When every question of a reading session has its answer, the core server shall
tell at most three findings about its summary, misunderstandings first, each
with a quote that is in the passage.
Rationale: a reader learns from what they wrote. A finding can give an answer
away, and one without proof can accuse a reader wrongly.

### QUIZ-007 Kind of a question
The core server shall store with each question whether it is basic, inferential
or a word question.
Rationale: understanding counts one kind, and the right answers of each kind are
a statistic of their own.

### THEME-001 A purchase keeps its price
When an account buys a theme, the core server shall record the theme, the price
paid and the moment, once for each theme, and keep them whatever the theme costs
later.
Rationale: what a reader spent is a fact. A changed price takes nothing from a
reader and gives nothing back.

### CHAL-001 An offer keeps its numbers
When the core server offers a challenge, the core server shall store its kind,
its day, the number that it asks, the reader's usual number that it names, and
its book, and keep them whatever the reader reads later.
Rationale: the reader said yes to these numbers. A number that moves with each
reading session cannot be reached with trust.

### CHAL-002 The answer to a challenge
When a reader accepts, postpones or skips a challenge, the core server shall
record the answer with its moment and its day, also after the offer lapsed, and
answer a repeat with the recorded state. It shall refuse another answer after an
acceptance or a skip, and a first one after a newer offer.
Rationale: an answer is a fact, and its response can be lost. A yes just after
midnight still counts, and one challenge at a time stays something extra.
