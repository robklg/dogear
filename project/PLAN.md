# Plan

Work on the code base that is considered and not started. An entry states
what to build and why, in a few lines. It leaves this file in the change
that builds it. The file holds nothing about an installation of the app and
nothing about people.

## Next

- **Work is never lost or stuck.** The browser app sends what it holds and the
  core server does not know: after `reading_session_unknown` it queues every
  fact of that reading session again (start, stop, summary, photos), so writes
  and stored photos carry the session's book and moments. Once per write, not
  spent by a second tab, not after a changed sign-in, and "Try again" allows it
  anew; a repeated stop refused as not reading counts as confirmed. Every
  refused summary that the summary screen does not show again, a too long one
  too, stays readable until accepted or discarded after a warning, also when
  its code is unknown to the build. A write that gets no answer holds back no
  write or photo of another reading session. The core server wins on what it
  has recorded; the device keeps the rest until the reader discards it. A
  refused start keeps the reading session and its time on the device. A flow
  test reloads at each step of a reading session.
- **The app opens without the core server or a network.** A service worker
  keeps the app shell, the device keeps the list of books with title and cover,
  and a reader can start a reading session from it. It needs HTTPS, which each
  installation provides.
- **Open reading sessions.** Opening a book from the books screen shows its
  unfinished reading sessions, to go on with or to abandon after a warning that
  this deletes it. An unfinished reading session plays no part until handed in:
  no words, no pages already read (changes SCAN-002), no part in following the
  story. Nothing deletes one by itself.
- **Grades of a page.** The page reader grades each page: `framing` (`whole`,
  `partial`, `clipped`) and `legibility` (`clear`, `partly`, `poor`). Grades
  are stored per page and nothing shows. Measure the false alarms on real
  photos.
- **Take a page again.** Mark only `clipped` and `poor` pages, and a `partial`
  page in the middle of a passage; a page read in part is normal use. The
  newest reading wins unless it is `clipped` or `poor` and an earlier one is
  not. A photo taken from the mark wins and replaces that page only, and
  removes nothing.
- **Missing page numbers.** Say where a gap of one or two numbers is, ignore
  stray numbers, let the reader add the page or go on, and never block. A later
  step is told of the gap: nothing is invented for it, and a statement about it
  is never a mistake.
- **Follow the book.** From the whole passage and the earlier key points, never
  from a summary, `claude-haiku-5-5` writes the key points, each with a page and
  a literal quote. The core server runs it in the background, 5 s after the
  last change of the photos; `DOGEAR_PAGE_READER` chooses the writer. Only new
  reading sessions get key points. What happened before comes from handed-in
  reading sessions, in the order of the page numbers, by date without them; a
  gap counts as missing pages. In books without page numbers, a check of the
  page breaks, if the evaluation shows that it works. The evaluation of
  `evals/` then runs the instructions of the worker.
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
- **Check and reward.** The summary is checked against the passage and the key
  points, with new questions where it shows a misunderstanding. A reader can hand in while photos are still being read or unsent,
  so the check waits for the pages: the core server has to learn which photos
  are still to come, and what to judge when one never arrives. Three
  multiple-choice questions cover what was missed; under 12 they are always
  asked. A complete summary gets the full score at once. Code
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
