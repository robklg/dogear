# Plan

Work on the code base that is considered and not started. An entry states
what to build and why, in a few lines. It leaves this file in the change
that builds it. The file holds nothing about an installation of the app and
nothing about people.

## Next

- **Language modes.** A parent sets a mode per reader and book language, and a
  reader may choose a harder one: Own (the summary, the quiz and the feedback
  in the app language), Mixed (answer options in the language of the book) or
  Book (all in the language of the book). Pages are never translated, and
  quotes stay in the language of the book.
- **Questions by reading level.** The questions fit the age range of the tier.
  Decide whether they also follow the reader's level, and what shows that
  level. An evaluation of the questions compares story notes with key points
  again, because the first one (`evals/results.md`) could not tell them apart.
- **Automatic photos of pages**, and reading speed on a parent's screen.
- **A limit on sign-in attempts.** The core server checks every password
  it is sent, so whoever reaches an instance can guess passwords without
  limit, and each guess costs an Argon2id hash. Decide the limit per
  account and per client address, and what a refused sign-in returns.
  Behind a proxy the client address comes from a header that only the
  proxy may set.
- **The timer after sign-out.** Decide whether a reading session keeps
  running when its reader signs out, and state it as a requirement.
- **A summary hint per age range.** The summary screen shows one hint under
  its question. Write a hint per tier of the account.
  `view.summaryHint` in `web/src/logic/view.ts` is the one place that chooses
  the hint.
- **Discard from the reading screen.** A reading session that was started by
  mistake can only be discarded after "Finish later", from the book screen,
  and nobody finds that. Offer "Discard", after a warning, where a reading
  session runs or awaits its summary. Decide how SCREEN-008 allows it.
- **The screens of a parent.** Decide what a parent sees of a reader's
  progress. A parent gets the screens of a reader and the household screen.

## Goals and dog-ears

A reader chooses what they want to improve, does the practice of it, sees it
grow and earns from the effort. The entries are in the order to build them;
the bookshelf and the finished book need none of the others. Each number is
a first value. Three rules hold for all of them:

- Dog-ears are earned for effort. A challenge is the one place where a
  result earns. A statistic is shown and earns nothing.
- A fact stores what a reader did, never what it earned. A changed rule
  recomputes every reading session.
- The numbers of a rule are in one place. The skills, the challenges and the
  themes are lists, and a new one is a new entry.

The entries:

- **Goals.** The skills are vocabulary, comprehension and reading speed. A
  goal is a skill that a reader chose to improve. After the sign-in a reader
  without a goal gets the onboarding: it takes them once through each
  setting of the account screen, with its present value or its default, to
  keep or to change: the app language, the book languages, the light or dark
  theme and the goals, at least one skill. The onboarding and the account
  screen are drawn from one list of settings, so a new setting appears in
  both. Decide what the onboarding asks a parent. A reading
  session records the goals in effect at its start. A goal decides the
  practice that a reading session asks and the statistics that stand in
  front. Decide whether a parent sets a goal for a reader.
- **Basic and inferential questions.** Every reading session asks basic
  questions, which check that the reader followed the story. Understanding
  comes from them, in every tier the same way. The comprehension goal adds
  its practice: inferential questions, and the summary in each tier but
  starter. Without the goal no summary is asked. The tier keeps the wording
  for an age. Changes QUIZ-003, SCORE-001 and SCREEN-031. An evaluation
  shows whether a model writes a question of a stated kind. Decide the most
  questions of one reading session.
- **Dog-ears.** One unit replaces stars and points in every tier
  (SCORE-002). The score of a reading session is the dog-ears it earned,
  shown with its parts: ten for each five minutes of reading time, up to 30
  minutes a day; a fixed amount for each practice done, about what the same
  minutes of reading earn, and beyond the limit of the day; a little for
  right answers; what a challenge earned. The total earned never drops. The
  balance is the total less the purchases and never shows below zero. A
  reading session from before this change earns nothing. The name is
  display text.
- **Streak.** The consecutive days with a reading session of 15 minutes or
  more, shown to the reader. A day in a streak earns more than a day alone;
  decide how much. Later: dog-ears keep a streak over a missed day.
- **Statistics over time.** A graph for each skill over a year, as the moving
  average over 30 reading sessions, a number that the reader can change,
  with a mark where a book starts: the reading speed, drawn with the
  understanding and counted where the understanding held; the words learned;
  the share of right inferential answers. Every reader also sees the days
  read and the reading time of each week. The goals decide which graphs
  stand in front. The app names a change only when it is larger than the
  noise.
- **Unknown words.** The practice of the vocabulary goal. After the photos
  the reader names the words they did not know: typed, picked from words
  that the app suggests as hard, or selected already from pencil underlines
  on the photos. The app explains each word as the passage uses it, and the
  questions ask about them. A later reading session asks again, and a word
  that is answered right then counts as learned. The reader browses their
  words in a collection. An evaluation shows whether a model finds pencil
  underlines on a photo; the practice works without them.
- **Challenges.** A challenge asks something extra, now and then and as a
  surprise. The reader accepts it, postpones it or skips it, and a missed
  one costs nothing. An entry states what it asks, when it is met, what it
  earns and the goal it belongs to. The offer and the answer are stored. The
  first ones: a reading speed a clear step above the reader's speed in the
  book so far, met only with the basic questions passed; a reading time for
  the week; a check of earlier words. Later: one that the household takes on
  together, without a ranking of its readers.
- **Themes.** The app has a light and a dark theme. A reader buys further
  themes with dog-ears, and the purchase stores the price paid. Some themes
  are only earned: by a streak of 30 days, a fifth finished book or a rare
  challenge. A price is set in days of regular reading, about two weeks for
  the first theme and four to six for a later one. Nothing for sale changes
  what is asked or measured. Later: looks of the shelf and of the spines.
- **Bookshelf.** The books screen shows the other books as spines on a
  shelf, each drawn from the colour of its cover, its title and its page
  count as thickness. A book that is made current moves to the place of the
  current book, so that a reader sees which book the action opens
  (SCREEN-010). With reduced motion nothing moves (SCREEN-011). Finished
  books stand on a shelf of their own, each with the statistics of its
  reading.
- **A finished book is celebrated.** When a reader finishes a book, the app
  celebrates it and shows the book progress: the days read, the reading
  sessions, the pages of a reading session on average, the reading time,
  the dog-ears earned, the words learned and how the statistics of the
  goals moved. Decide whether a finished book ends with questions or a
  report about the whole book.

## Later

- **Read on in an unfinished reading session.** After "Finish later", "Go on"
  leads to the photos or the summary only, so a reader who wants to read
  further in the same reading session cannot start the timer again. Offer
  that beside finishing it. A reading session has one start and one stop, and
  moves on in one order (SES-001), so the time of its timer (SES-005) then has to
  be the sum of several stretches, without the time in between. Decide what
  happens to the photos and the text that are there already, and whether a
  stop by mistake is undone the same way.

- **A reader disputes a mistake.** A reader who does not agree with the right
  answer of a question asks for a second look.
  It reads the full text of the passage and of the earlier reading sessions,
  not the story notes, because a wrong note can be the cause. In doubt the
  reader is right, and a dispute never lowers a score. Decide whether another
  model takes the second look, by an evaluation with false accusations; whether
  each mistake gets one before a reader sees it; and what happens when the text
  of a page was read wrongly from its photo. A dispute and its outcome are
  stored, as they show where the check fails.

- **Preview environments.** A pull request gets an instance of its own, to
  try a change before it reaches `main`: a namespace and a database per pull
  request, made and removed by the pull-request generator of Argo CD.
- **Faults of the browser app reach the core server.** The browser app
  records a fault only in the browser's console, so a defect on a reader's
  device stays unseen. Add an operation `POST /faults` to
  `api/openapi.yaml`. The browser app sends each recorded fault once,
  without a retry. The core server writes one log line and stores nothing.
  The fault record holds no text of a person (FAULT-002); the name of an
  error and the places in the code need a validated type in the logs
  package. Open: whether the operation needs a sign-in, and whether the
  places in the code are sent together with an identifier of the build.
- **CI on a pull request.** The workflows of `.github/workflows` have run
  on a push of `main` only. Requirements: a pull request runs every part
  of `make check` except the privacy check, which the `pre-push` git hook
  runs before the commits are published, and the report for the maintainer;
  a pull request from a fork passes without a secret; the images are built
  and started, so a renamed entry point fails in CI and not at a deployment.
  CI builds the images and never starts them.
- **Dependency updates by Renovate.** `.github/renovate.json` is written
  and has never run. Requirements: updates arrive once a week, in one pull
  request for each group; versions that are pinned in several files move
  in one pull request; a commit and a title of Renovate pass the commit
  message check; a new major version of Python or PostgreSQL stays a
  decision of a maintainer.
- **Bounds in the HTTP contract.** `api/openapi.yaml` states no length of a
  book title or a summary and no range of a page count. The domain holds
  them, and a test binds the stand-ins of the browser app to the domain.
- **Two tabs that write within the delay of the browser's storage.** A tab
  can read a stored record that lags behind another tab and write over a
  later change. Closing it needs a merge of both records.
- **A code for each refusal of the assessment worker.** A refusal by the web
  framework other than 404 and 405 gets the code `request_malformed`.
