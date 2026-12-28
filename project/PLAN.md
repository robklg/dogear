# Plan

Work on the code base that is considered and not started. An entry states
what to build and why, in a few lines. It leaves this file in the change
that builds it. The file holds nothing about an installation of the app and
nothing about people.

## Next

- **Text that stands sideways.** A photo of a spread that was taken with the
  book turned a quarter lost lines and mixed their order, and the same pages
  upright were read whole. A reader can turn a photo by hand. Text that stands
  sideways or upside down is to be read as well as upright text: the photo is
  turned before it is read, or the reader is told at once. The browser app
  does both once the page reader names the orientation of a page, and
  `TURNING` in `web/src/logic/orientation.ts` chooses. The worker does not ask
  for the orientation: in two runs of `make eval SET=pages` the question made
  the text of upright photos differ too much in one of three repetitions, and
  the right edge was named for 10 to 12 of 15 turned photos, where the rule
  asks for 90 % (`evals/results.md`). Decide whether another model, or a
  request of its own, names the edge. A sentence that things around the book
  leave a page whole was measured only together with that question: it judged
  14 and 20 of 30 whole pages as whole, and the present instructions 22 and
  21. Measure it alone or drop it.
- **A whole page that is judged as cut off.** A page that is whole in its
  photo, with things around the book, is judged `partial` or `clipped` in
  about three of ten readings, and the judgement changes between readings of
  the same photo (`evals/results.md`). The app then asks for a photo that is
  not needed. A region with room around the pages was judged whole more
  often, and one cut at the edge of the paper less often. Decide what the app
  asks of a judgement that does not reproduce: a second reading before a
  reader is asked, a judgement from the text itself, such as a line that
  breaks off, or a mark that asks less.
- **Photos while reading.** A reader who reads for long photographs pages
  along the way. A small camera button on the reading screen opens the camera
  for pages. The timer pauses while the camera is open and starts again when
  it closes. The reader takes several photos, sees each one at once and that
  it was taken, and does not wait for what the page reader makes of it. The
  camera says which page likely comes next, from the pages read so far. A
  photo to take again is asked for only when the camera opens the next time,
  and once; what is open after that shows on the scan screen after the stop,
  as today. The scan screen shows the photos taken while reading with what
  became of them. It is optional and takes no attention from reading. It
  builds on both entries about the camera.
- **Photos and answers kept for a while.** A photo of pages is not stored, so
  a page that was read wrongly cannot be looked into afterwards. An instance
  can keep each photo and each raw answer of a model for a number of days,
  seven unless set, and deletes them after that. It is off unless the
  configuration of the instance switches it on. The worker keeps photos in
  development already (`kept_photos.py`). Decide where they are kept so that
  one value switches it on, who is told that photos are kept, what else of a
  reading session helps to look into a complaint, and how a maintainer gets
  at what was kept for one photo with one command.
- **A dictionary for unknown words.** An explanation is what a model writes,
  and nobody notices a wrong one. An unknown word is looked up in a
  dictionary outside the instance, and what it says goes to the model, which
  still decides what the word means in its sentence. Only the word and its
  language leave the instance, and without an answer of the dictionary the
  model explains as today. A word that the stored text does not hold gets no
  explanation and no word question (WORD-005), stays in the collection and
  can never be learned: it gets a general explanation, marked as general.
  Decide the dictionary by its licence and its coverage of Dutch and English,
  whether a general explanation has a word question, and what an evaluation
  measures.
- **Basic questions that a reader answers from memory.** The rubric asks for
  basic questions "whose answer the passage states: what happened, to whom,
  where", spread over the passage. It gets questions about one sentence each,
  which a reader who followed the passage has to look up. A basic question
  shows whether the reader followed the passage. The model decides what
  matters in this text, whatever kind of text it is, and the rubric names no
  type of question. The test: a reader who followed the passage answers from
  memory. An evaluation rates each basic question by that test, before and
  after, and asks about the same passages with and without a summary, to see
  whether the questions follow the summary. A wrong option that gives itself
  away, such as one that starts with "only", is a fault too.
- **A retelling that fits the text and the reader.** The instructions for a
  retelling speak of a child, of what happened, of words that a child knows
  and of the order in which it happened. They know neither the tier of the
  reader nor the kind of text, so a parent who reads an essay gets a line of
  thought back as a list of events in simple words. The story notes have the
  kinds event, character and open question, and an argument has no place in
  them. The retelling fits the text and the tier of the reader, and the
  instructions name no kind of text. Decide whether a story note gets more
  freedom where a text tells no story. An evaluation rates the retellings of
  a story and of an informative text, before and after.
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

## Later

- **Questions or a report about a whole book.** A finished book ends with its
  celebration. Decide whether a reader can also ask for a few questions or a
  short report about the whole book, later and only when they want to. Decide
  what it is made from, because the text of every passage can be too large for
  one request and a story note can be wrong; what a book with few or no photos
  gets; whether an answer earns; and how an evaluation over whole books
  measures it. It never holds up the celebration.

- **A challenge of the household.** The household takes on one challenge
  together, such as a reading time for the week. It shows what all did
  together and no ranking of its readers. Decide who accepts it, what each
  earns, and what a reader sees of the others, because a reader sees no other
  account today (ACC-007).
- **Dog-ears keep a streak.** A reader spends dog-ears to keep a streak over a
  missed day. Decide the price, and what is stored of it.
- **Looks of the shelf and of the spines.** A reader buys them with dog-ears, as
  a theme. Decide what a look changes, because the colour and the thickness of a
  spine tell its book (SCREEN-046).
- **The summary steers an inferential question.** Where a summary leaves out
  a reason or gets something wrong, one inferential question goes there, so
  that the reader finds it before the finding is told. A model that is
  steered may turn around the summary and miss the rest of the passage.
  Decide by an evaluation of the same passages with and without a summary.
- **A summary in place of basic questions.** A summary that shows that the
  reader followed the passage could take the place of some or all basic
  questions. Understanding is derived from the answers to the basic
  questions, and a right answer earns a point, so decide what stands in for
  them, and how often a model takes a summary for more than it shows.
- **A misread number that joins two pages.** Where the number of a page of
  poor legibility is misread as that of another photographed page, the two
  count as one page (SCAN-013). The number that is told of the page beside
  it can then be that of a page that was photographed well, and the reader
  is asked to take the wrong page again. SCAN-047 to SCAN-050 keep a wrong
  number from being told in the other cases that were found. Decide whether
  a page of poor legibility joins another by its number alone or only by
  text that matches, and measure on real photos how often a number is
  misread as that of a nearby page.
- **The PostgreSQL image of the tests by digest.** `compose.yaml` names the
  image of the database for the contract tests and the flow tests by a tag.
  A tag can be moved to another image, so two runs of the tests of one
  commit can use different images. Name the image by its digest, with the
  tag beside it for a person who reads it, and say how the digest is raised.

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
- **The cost of the finished books and of the balance.**
  `GET /finished-books` derives the statistics of every reading session of
  every finished book, and the browser app asks again after each hand-in,
  stated reading time and message that the pages are complete, also of a book
  that is not finished. Ask again after these only for a finished book.
  `GET /statistics` reads every reading session of the account too.
  `GET /balance` derives the score of every reading session of the account,
  and the browser app asks for it on the screen of a submitted reading session
  too. `POST /challenge` derives the same facts while a challenge runs or one
  is due, and `GET /account/themes` and `POST /account/themes` derive them for
  the account screen, the onboarding and the themes screen. The celebration
  asks for `GET /finished-books` each time it opens and, for a goal with a
  graph of averages, for `GET /statistics`. A stored sum would have to follow
  every corrected fact.
- **A code for each refusal of the assessment worker.** A refusal by the web
  framework other than 404 and 405 gets the code `request_malformed`.
