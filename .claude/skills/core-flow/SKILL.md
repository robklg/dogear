---
description: Add a core flow, as its line in the root CLAUDE.md and its one flow test. Use only when the person names a journey through the app as a core flow.
argument-hint: <journey>
---

# Core flow

Goal: a journey that the person names as essential becomes a core flow:
one line in the root `CLAUDE.md` and exactly one flow test that protects
it.

The journey: $ARGUMENTS

Scope: the maintainers decide what a core flow is. Add the core flow that
the person names. Propose none yourself. Leave every existing core flow
and flow test as it is, unless the person asks for that change in so many
words.

`CLAUDE.md` and `web/flows/` are protected paths. Before each edit, say
which file and why. The session then asks the person.

Steps:

1. When no journey is given, ask for it. Write the journey as one
   sentence in the terms of `LANGUAGE.md`, from the first screen to the
   last thing that the reader or the parent sees, as the lines under
   "Core flows" in `CLAUDE.md`. Ask the person to confirm the sentence.
2. Check that the app does the whole journey today. Find each screen in
   `web/src/components/` and each text in `web/src/messages/en.ts`. When a
   part is missing, tell the person which part and stop: `/feature` builds
   it first.
3. Add a line at the end of the "Core flows" section of `CLAUDE.md`: a
   hyphen, the ID and the sentence. The ID is `FLOW-` and the highest
   number of the section plus one, in three digits.
4. Write one new file beside `web/flows/first-reading-session.spec.ts`,
   named after the journey, and copy its shape:
   - One test. Its line starts with `test("`, the ID and the sentence.
   - Find each element by its role and its label, with the helpers of
     `web/flows/app.ts`. The names are the texts of
     `web/src/messages/en.ts`.
   - Call `expectScreen` on each screen that the journey shows. It checks
     the heading and the accessibility of the screen.
   - A helper that is missing is a new function in `web/flows/app.ts`.
   - All flow tests of a run share the one account and the one database of
     `web/flows/stack.ts`. Give the test data of its own, such as a book
     title that no other flow test uses. When the journey needs another
     account, tell the person and stop.
5. Run `make test-flows`. When the new test fails because it names a
   screen or an element other than the app does, repair the test. When it
   fails because the app does not do the journey or a screen fails the
   accessibility check, or when another flow test fails, stop and report
   it to the person.
6. Run `make check`. Repair what your change caused, and report every
   other failure to the person.
7. Report to the person: the line, the file of the test and the screens it
   checks. Say that both are protected paths, which the maintainer
   reviews. Propose a commit message that follows the working rules of
   `CLAUDE.md` and names the ID.
