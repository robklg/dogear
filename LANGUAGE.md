# Language

The terms of the domain. Code, tests, the HTTP contract, translations and
commit messages use these terms. An `_Avoid_` line lists synonyms that are
not used for the term.

## People

**Reader**: A child who reads books and records reading sessions in the app.
_Avoid_: student, pupil, learner

**Parent**: An adult in the household who follows a reader's progress and manages accounts.
_Avoid_: guardian, supervisor, caregiver

**Household**: The readers and parents served by one instance of the app.
_Avoid_: tenant, organisation

**Account**: The identity with which a reader or a parent signs in.
_Avoid_: user, login

**App language**: The language in which an account uses the app. While it has none, the browser decides.

**Theme**: The colours in which an account sees the app. The light and the dark theme belong to every account; a further theme is bought or earned. While an account has chosen none, the device decides between light and dark.

**Owned theme**: A theme that an account can choose: light, dark, one that it bought, or one whose condition its reading meets.
_Avoid_: unlocked

**Setting**: A choice on the account screen about how an account uses the app: the app language, the book languages, the theme or the goals.

**Onboarding**: The screens that take a reader without a goal once through each setting.
_Avoid_: wizard, tutorial

**Birth date**: The day a reader was born. Only a parent sets it and sees it.

**Tier**: A named level that decides how a reader is asked, whether a summary can be asked and skipped, and for whom a retelling is written: the given tier, else that of their age, else the highest.

**Given tier**: The tier that a parent gave a reader. It stands in place of the tier of their age, above or below it, until a parent chooses the tier by age.

## Reading

**Book**: A work a reader is reading or has read, with its properties such as page count and word count. It belongs to the account that added it, and only an account that it belongs to starts to read in it.

**Current book**: The book the books screen offers to open: the one a reader last chose, added or started on the device, else the book added last.

**Book language**: A language in which an account reads books, as a code of ISO 639-1. An account has none until it sets them, then one to ten, in order; the add-book form offers them, or the language of the app while there are none.

**Candidate**: A book that matches a search in the catalogue, the service outside the instance that the core server asks for books, with the publisher and year of its edition, shown and not stored. It is not a book of the household until a reader or a parent adds it.

**Translator**: Who translated a book, as a candidate or a recognition names them. It is shown and not stored in the book.

**Fallback catalogue**: A second catalogue that answers a search where the catalogue finds nothing on a page.

**Recognition**: The title, the author, the translator, the ISBN and the language of a book, as an LLM reads them from a photo of its cover or from a search text. A part it cannot read is missing. It is not stored.

**Reading session**: A period in which a reader reads one book, in one or more reading intervals. It ends when the reader hands it in, with a summary or, where none is asked or the reader skips it, without.
_Avoid_: sitting, reading block

**Reading interval**: The time from one start of the timer of a reading session to the next stop. A reading session has one or more. Its day is the date on which it started, where the reader was.
_Avoid_: stretch, lap

**Pause**: The time between two reading intervals of one reading session. It counts nowhere.

**Day of a reading session**: The day of its first reading interval. One recorded before days were has none.

**Unfinished reading session**: A reading session that is not handed in. Of it, only the reading intervals that ended count, for the streak and the statistics over time. A reader goes on with it, reads on or discards it.
_Avoid_: open reading session, abandon

**Reading time**: How long a reader read in a reading session: as they stated it, else the likely reading time where the timer ran far longer, else the time of the timer, which is the sum of its reading intervals.

**Likely reading time**: The words of a passage divided by a reading speed.

**Reading speed**: The words a reader reads in a minute, in one reading session, from their earlier reading sessions or as usual for their age.

**Passage**: The text a reader read during one reading session, as the pages of its scans, each page once, in order.
_Avoid_: excerpt, fragment, book text

**Page**: One page of a book, with its number where it prints one.

**Bookmark**: Where a reader is in a book: the reading session handed in last since the book was last finished, with its last page and its words. A book without such a reading session has none.

**Retelling**: A few sentences in the app language that bring back to a reader what they read in their last reading session, as a model writes them for their tier from its story notes.

**Missing page**: A page of the book between two pages of a passage that no photo shows.

**Page break**: The place between the end of one page of a passage and the start of the next. The text runs on over it, does not, or it is unclear.

**Story note**: An event with its reason, a character or an open question of a passage, as a model writes it to follow the story, with a literal quote of the passage.

**Framing**: How much of a page its photo shows: whole (all its text, also where the paper, the page number or a running head goes on outside the photo), partial (lines above or below are missing) or clipped (the edge of the photo cuts words off).

**Second look**: A second request about a photo, for a page that the page reader called partial or clipped: whether an edge of the photo cuts its text. It can make the framing whole and changes nothing else.

**Legibility**: How well the words of a page can be read on its photo: clear, partly or poor.

**Orientation**: The edge of a photo at which the top of a page lies: top (the text stands upright), right, bottom (upside down) or left.

**Region**: The part of a photo that a reader selected because they read only that. Only the region is sent, and the photo that it was made from stays on the device.

**Spread**: Two facing pages of an open book.

**Scan**: One photo of one or two pages, as the number, the text, the word count, the framing and the legibility of each page that was read on it, and its orientation where the page reader named one. The photo itself is stored only as a kept photo.

**Kept photo**: A photo of pages that the core server keeps for the retention period, so that a maintainer can look into a complaint.

**Raw answer**: What a model returned to one request, before the assessment worker checked it, with why it stopped, the model and the version of the instructions.

**Retention period**: The number of days for which an instance keeps photos and raw answers. An instance without one keeps neither.

**Complaint**: What a reader or a parent says is wrong with a page, a word or a question.
_Avoid_: ticket, bug report

**Viewfinder**: The live picture of the camera on a screen, which shows the whole picture that a photo would hold.

**Retake**: A photo of pages taken in place of an earlier one that shows a page badly.

**Retake request**: That the camera asks a reader who photographs while reading to take an earlier photo again. It is made once for each photo, and not for a photo that was taken in place of another one.

**Awaited photo**: A photo of pages that has no answer yet: the app prepares or sends it, or it waits to be sent again.

**Photo being read**: A photo of pages that the app prepares or sends, or one with its answer while the app first asks for its marks or removes a photo that those marks can depend on. A photo answered before the app opened the reading session is none.

**Provisional photo**: A photo that was read, is not being read and has no mark, but can still get one: its marks or those of a retake of it are not known, or it gives the first or last page with text while another is awaited or being read.

**Likely next page**: The page after the highest page number read in a reading session, which the camera names. It is a derived value.

**Finished book**: The fact that a reader read a book to the end. The book is finished until the reader hands in a reading session in it that stopped later.

**Celebration**: What a reader sees when they finish a book, and can open again while it is finished: its cover, the statistics of that reading and how the goals went.

**Spine**: The narrow side of a book, in the colour of its cover, with its title, and as thick as its page count tells.

**Shelf**: A row of spines on the books screen: the finished books, or the other books apart from the current book.
_Avoid_: grid, rack

**Summary**: What a reader writes in their own words after a reading session.
_Avoid_: recap, synopsis

**Skipped summary**: A summary that was asked of a reader of the tier explorer and that they went on without. It earns no points. The reader can still write it until a question of the reading session has an answer.

**Quiz**: A short set of questions about a passage that tests comprehension.
_Avoid_: exam, questionnaire

**Assessment**: The judgement of a reading session against its passage: the findings about its summary and the questions, with the model and rubric that produced it.
_Avoid_: grade, verdict, marking

**Basic question**: A question that shows whether a reader followed the passage. The passage tells its answer, and a reader who followed it answers from memory. The model decides what matters in the text, whatever kind of text it is.

**Inferential question**: A question whose answer follows from the passage and is not stated in it, such as why somebody does something.

**Rewording**: A second request about the basic and inferential questions of an assessment whose book language differs from the app language. It sees the questions and not the passage, and changes their words and nothing else.
_Avoid_: polish, post-edit

**Finding**: One thing that a summary got wrong (a misunderstanding) or left out, with the quote of the passage that shows it.

**Practice**: What a goal adds to a reading session, such as inferential questions, a summary and the search for unknown words.

**Unknown word**: A word, or a few words together, that a reader named in a reading session because they did not know it, with the way they named it: typed, suggested or underlined.

**Near match**: The word, or the few words together, of a passage that a typed unknown word is taken as, because only a few letters or a space differ.
_Avoid_: fuzzy match, correction

**Hard word**: A word of a passage that a model takes as hard for the ages of a tier. It is suggested and not stored.

**Underline**: A line that a reader drew under a word of a page, or under a few words together, mostly in pencil. It can go on under the next line of print.

**Explanation**: What an unknown word means in the sentence that holds it, with the other word of that sentence where the meaning depends on it, or in general, in the app language, as a model writes it.

**General explanation**: An explanation of an unknown word that the passage does not hold: its usual meaning, without a quote of the book.

**Dictionary**: The service outside the instance that the core server asks what a word can mean.

**Dictionary entry**: What the dictionary says of one word in one language: its meanings, with the addresses of its pages. The model reads it, and no reader sees it.

**Word question**: A question about what an unknown word means in its sentence, or in general where its explanation is a general one. It is asked in the reading session of the word and asked again in later ones and in a challenge.

**Understanding**: How well a reader understood a passage, from 0 to 100, derived from their answers to the basic questions.

**Score**: What one reading session earned, in points, with its parts: the reading time, a day in a streak, each practice that was done and the right answers.

**Point**: The unit in which a score and a balance count. The texts of the app call it a dog-ear.

## Progress

**Skill**: What a reader can improve: vocabulary, comprehension or reading speed.

**Goal**: A skill that a reader, or a parent who reads, chose to improve. A reading session holds the goals of its start.
_Avoid_: objective

**Fact**: A stored record of something that happened: a reading session, a summary, a quiz answer, an assessment.

**Derived value**: A value computed from facts and never stored as a source of truth, such as reading speed or a streak.
_Avoid_: cached value, aggregate

**Streak day**: A day with 15 minutes or more of reading time of a reader in all.

**Streak**: The number of streak days that follow each other without a gap. It stands until a whole day passes that is none.
_Avoid_: chain

**Statistic**: A derived value that the app shows as a number with its name, such as the reading time in a book.
_Avoid_: metric, KPI

**Book progress**: The statistics of a reader in a book, over the reading sessions that they handed in since they last finished it.

**Reading overview**: What a parent sees first of the reading of a reader: the days read, the streak and the book read last.

**Book read last**: The book of the reading session of a reader that started last. For a parent it stands in for the current book, which only the device of the reader knows.

**Latest reading of a book**: The reading sessions that a reader handed in of a book since they last finished it or, while the book is finished, those of the reading that ended with that finish.

**Figure of a book**: A statistic that tells how a reader gets on with a book: the understanding, the reading speed or the unknown words per 1000 words read, over its latest reading.

**Usual figure**: The same statistic over the last reading sessions of the reader in other books of the same book language.

**Statistics over time**: The graphs of an account over the last 52 weeks, with the numbers of this week.

**Graph**: A line or bars that show a statistic over time. That of a skill shows moving averages over reading sessions; that of the weeks shows a sum for each week.
_Avoid_: chart, diagram

**Day read**: A day on which a reader started a reading interval that ended, however short. A streak day needs more.

**Start of a book**: The first reading session that a reader handed in of a book, or the first since they finished it.

**Learned word**: An unknown word whose word question was answered right when a later reading session or a challenge asked it again. It is a derived value.

**Collection**: The unknown words of a reader, each once, with its explanation and whether it is learned.
_Avoid_: glossary

**Balance**: The points that an account has: what all its reading sessions and met challenges earned, less the prices of its purchases.

**Price**: What a theme costs, in points.

**Purchase**: The fact that an account bought a theme, with the price it paid.

**Condition**: What earns a theme that is not for sale, such as a streak of 30 days.

**Challenge**: Something extra that the app offers a reader now and then, with what it asks, when it is met, what it earns and the goal it belongs to, if any.
_Avoid_: quest, mission

**Challenge offer**: A challenge as the app put it to a reader on a day, with the numbers that it asks and its book, if any. It shows for seven days, until the reader accepts or skips it.

**Challenge answer**: That a reader accepted, postponed or skipped a challenge offer. What they choose for a question of the challenge is an answer to a question, as in a quiz.

**Run**: The seven days in which an accepted challenge can be met, from the day of the acceptance on.

**Met challenge**: An accepted challenge whose condition the facts of its run fulfil. It is a derived value.

**Reward**: Something a reader earns from derived values, such as points or a theme.
_Avoid_: prize, achievement, trophy

## Project

**Core flow**: A journey through the app that the maintainers have named as essential. One flow test protects it.
_Avoid_: happy path, critical path, golden path

**Flow test**: An integration test that drives the whole app through a browser.
