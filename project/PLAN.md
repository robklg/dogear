# Plan

Work on the code base that is considered and not started. An entry states
what to build and why, in a few lines. It leaves this file in the change
that builds it. The file holds nothing about an installation of the app and
nothing about people.

## Next

- **Follow the book.** From the whole passage and the earlier story notes, never
  from a summary, `claude-haiku-5-5` writes story notes: events with their
  reasons, characters and open questions, each with a page and a literal quote.
  A note whose quote is not in the passage is not used, and stays stored so that
  the quality of the notes can be inspected.
  The core server runs it in the background, 5 s after the
  last change of the photos; `DOGEAR_PAGE_READER` chooses the writer. Only new
  reading sessions get story notes. What happened before comes from handed-in
  reading sessions, in the order of the page numbers, by date without them; a
  gap counts as missing pages. Nothing is invented for a missing page, and a
  statement about one is never a mistake. A check whether the text runs on from
  page to page, with an evaluation first: it is the weaker clue, so it can
  withdraw a warning where a number was misread and raises none by itself; in
  books without page numbers, a check of the page breaks, if the evaluation
  shows that it works. The evaluation of `evals/` then runs the instructions of
  the worker.
- **Tiers.** The account holds a birth date. Named tiers with adjustable age
  limits decide what a reader is asked, and a parent can give a reader a
  higher tier. Default: under 12 a quiz only, from 12 a summary first.
- **The language of an answer.** Pages are never translated. A parent sets a
  mode per reader and book language, and a reader may choose a harder one: Own
  (the summary, the quiz and the feedback in the reader's own language), Mixed
  (answer options in the language of the book) or Book (all in the language of
  the book). An account needs its own language. Quotes stay in the language of
  the book.
- **A screen per book,** after "Follow the book". For a book read in before,
  tapping it or "Start reading" opens a screen with the last page, the words,
  the reading sessions and a short retelling under "Last time" in the language
  of the mode, shown only after the summary or quiz of that session. Reading
  starts from there. A book never read starts at once.
- **Check and reward.** The summary is checked against the passage and the
  story notes, with new questions where it shows a misunderstanding. A reader
  can hand in while photos are still being read or unsent,
  so the check waits for the pages: the core server has to learn which photos
  are still to come, and what to judge when one never arrives. Three
  multiple-choice questions cover what was missed; under 12 they are always
  asked. The questions fit the age of the reader; decide whether they also
  follow the reader's level, and what shows that level. An evaluation of these
  questions compares story notes with key points again, because the first one
  (`evals/results.md`) could not tell them apart. A complete summary gets the full score at once. Code
  computes the score: stars for the younger tiers, points from 12. A wrong
  answer points to the page. The output of the model is checked against its
  format and asked again. While the questions of a quiz without a summary are
  made, the reader sees the words they read count up, and "still processing" up
  to a time limit, then a button to try again; the reader can always go on. A
  score can be found again after Done. The flow then becomes a core flow.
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
  its question. Decide where a reader's age range is kept, and write a hint
  per range. `view.summaryHint` in `web/src/logic/view.ts` is the one place
  that chooses the hint.
- **A blank summary.** Decide whether a reader may end a reading session
  without a summary, and state it as a requirement.
- **The screens of a parent.** Decide what a parent sees of a reader's
  progress. A parent gets the screens of a reader and the household screen.

## Later

- **Read on in an unfinished reading session.** After "Finish later", "Go on"
  leads to the photos or the summary only, so a reader who wants to read
  further in the same reading session cannot start the timer again. Offer
  that beside finishing it. A reading session has one start and one stop, and
  moves on in one order (SES-001), so its reading time (SES-005) then has to be
  the sum of several stretches, without the time in between. Decide what
  happens to the photos and the text that are there already, and whether a
  stop by mistake is undone the same way.

- **A reader disputes a mistake,** after "Check and reward". A reader who does
  not agree with a mistake in their summary or quiz asks for a second look.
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
