---
paths:
  - "web/src/**/*.{ts,tsx}"
---

# A new behaviour in the browser app

Goal: a behaviour is decided in one place that a test reaches without
rendering, and a screen can be redesigned without changing it. Take the
steps in order and copy the file that a step names. New logic, a new API
function and a new mock handler each get a test of their own.

1. Logic first. A decision, a state or a derived value is a function or a
   signal under `web/src/logic`, with a test beside it that renders nothing:
   `web/src/logic/books.ts` and `web/src/logic/books.test.ts`. The logic
   gets the core server, the clock, the storage and the timers as ports of
   `web/src/logic/ports.ts`. A test passes the fakes of
   `web/src/test/fakes.ts`.
2. A read of the core server uses `createRead` of `web/src/logic/read.ts`,
   as `web/src/logic/books.ts` does: it repeats an unanswered request with
   backoff, `wake` repeats it at once, and the latest answer wins. A value
   that a write on the device changes is asked for once no write of its
   reading session is pending: `web/src/logic/assessment.ts`.
3. Add one function for an operation to `web/src/api/index.ts`. It returns
   an `Answer`, and `shaped` checks the data with the generated validator.
   The logic names the function in a port, branches on the `kind` of the
   answer and catches nothing.
4. A component renders signals of the logic and passes events to it:
   `web/src/components/BooksScreen.tsx`. It holds no state, no bound, no
   decision and no format. A value as a person reads it is a signal of the
   logic, as `view.elapsed`. So is what a screen says in a state, such as
   while a value is not known: a signal that holds a message key.
5. Text is a key in both catalogs of `web/src/messages`. A new rejection
   code of the core server joins `problemCodes` in `web/src/logic/ports.ts`
   and gets its key in `web/src/logic/message-keys.ts`.
6. A screen test opens the app with the helpers of `web/src/test/app.tsx`
   and finds an element by its role and its label, as a person does:
   `web/src/components/BooksScreen.test.tsx`. Its title starts with the ID
   of the requirement it carries.
7. Both stand-ins answer the new operation from `web/src/mock/core-server.ts`
   as the core server does, so a test and `make run-web` show the same.
