---
paths:
  - "web/src/**/*.{ts,tsx}"
---

# A new behaviour in the browser app

Goal: a behaviour is decided in one place that a test reaches without
rendering, and a screen can be redesigned without changing it. Take the
steps in order and copy the file that a step names.

1. Logic first. A decision, a state or a derived value is a function or a
   signal under `web/src/logic`, with a test beside it that renders nothing:
   `web/src/logic/books.ts` and `web/src/logic/books.test.ts`. The logic
   gets the core server, the clock, the storage and the timers as ports of
   `web/src/logic/ports.ts`. A test passes the fakes of
   `web/src/test/fakes.ts`.
2. `web/src/api/index.ts` is the only caller of the generated client. Add
   one function for an operation. It returns an `Answer`, and a guard of
   `web/src/api/guards.ts` checks the data. The logic names the function in
   a port and branches on the `kind` of the answer.
3. A component renders signals of the logic and passes events to it:
   `web/src/components/BooksScreen.tsx` and
   `web/src/components/AddBookForm.tsx`. It holds no state, no bound and no
   decision. What a screen says in a given state is a signal of the logic
   that holds a message key.
4. Text is a key in both catalogs: `web/src/messages/en.ts` and
   `web/src/messages/nl.ts`. A new rejection code of the core server is
   added to `problemCodes` in `web/src/logic/ports.ts` and gets its key in
   `web/src/logic/message-keys.ts`.
5. A screen test opens the app with the helpers of `web/src/test/app.tsx`
   and finds an element by its role and its label, as a person does:
   `web/src/components/BooksScreen.test.tsx`. A test title starts with the
   ID of the requirement it carries.
6. The mock API of `web/src/mock/household.ts` answers the new operation as
   the core server does, so `make run-web` shows the behaviour.
