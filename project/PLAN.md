# Plan

Work on the code base that is considered and not started. An entry states
what to build and why, in a few lines. It leaves this file in the change
that builds it. The file holds nothing about an installation of the app and
nothing about people.

## Next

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
- **A smarter search of the catalogue.** The search finds a book by its
  title and its author. Beside the search field, a language picker offers
  "Any language" and the book languages of the account; it starts at "Any
  language", and the device keeps the last choice. The language of the app
  is no hint for the language of a book. The candidates offer their authors
  as chips that narrow the list. Candidates arrive in pages of ten, at most
  five pages, and the next page loads when the list is scrolled to its end.
- **Recognise a book with an LLM.** A reader or a parent sends a photo of a
  book cover, and an LLM names the book; the search continues with the
  candidates of the catalogue. The photo goes to Anthropic, to Claude Haiku
  5.5, and is never stored or logged. When the catalogue finds nothing for
  a typed text, an LLM splits the text into a title and an author, and the
  search runs again with them.

## Later

- **Preview environments.** A pull request gets an instance of its own, to
  try a change before it reaches `main`: a namespace and a database per pull
  request, made and removed by the pull-request generator of Argo CD.
- **The app loads without the network.** A service worker keeps the app
  shell, so an installed app opens during an outage. It needs HTTPS, which
  each installation provides.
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
