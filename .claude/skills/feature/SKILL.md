---
description: Build a feature of the app from an idea, with its requirement, its tests and its code. Use when the person describes a behaviour that the app does not have yet, or asks to add or build something.
argument-hint: <idea>
---

# Feature

Goal: an idea becomes a finished change that holds its requirement, the
tests that carry its ID and the smallest code that passes them.

The idea: $ARGUMENTS

At every step:

- When the idea leaves a product decision open, such as who sees a value or
  what happens at a bound, ask the person and wait. Decide none yourself.
- Before you edit a protected path (working rules of `CLAUDE.md`), say
  which path and why. The session then asks the person.
- When a test that existed before this change fails, and it lies under a
  protected path or in `web/flows/`, stop and report it to the person.
  Leave the test as it is.
- Add no dependency. When the change needs one, stop: the maintainer
  approves a dependency first.
- The working spec stays in the session.

Steps:

1. Restate the idea in one or two sentences, in the terms of `LANGUAGE.md`,
   and show them to the person. When no idea is given, ask for it. Ask the
   person to decide each product decision that the idea leaves open. For a
   value that a screen shows, ask in which format it is shown, and what the
   screen shows while the value is not known, during an outage of the core
   server and after a write that still waits on the device. List each new
   term of the domain with its name in the HTTP contract for the person.
2. Read `.claude/rules/feature-path.md`. Name the capability that the idea
   belongs to, such as books, and list the steps of the rule that the idea
   needs.
3. Write the requirement in the `CLAUDE.md` of the module whose code
   decides the behaviour: one of `server/*/CLAUDE.md`, `web/CLAUDE.md` and
   `web/src/components/CLAUDE.md`. It is a heading with a new ID and a
   title, one EARS statement and a line that starts with `Rationale:`, as
   in `server/domain/CLAUDE.md`. The statement says the outcome for the
   person, not the mechanism. Each decision of step 1 is in the statement
   or in a requirement of its own. For the ID, take the prefix of the
   requirements on the same subject, such as `BOOK` for a book or `SCREEN`
   for what a screen shows, and the highest number of that prefix in all
   `CLAUDE.md` files plus one. A new subject gets a new prefix of two to
   eight capitals. When the idea changes what an existing requirement
   states, follow `/requirement` for that part.
4. Write one test that carries the ID, in the tests of that module. A
   Python test carries it as `@pytest.mark.requirement("BOOK-003")`, a test
   of the browser app at the start of its title. Run `make test-unit`, or
   `make test-contract` for a test in a `contract` directory. See the test
   fail on the behaviour that is missing: a name that does not exist yet,
   or an assertion that does not hold. A failure with another cause, such
   as a typo, is repaired in the test first.
5. Build the steps of your list in the order of the rule. For each step
   but the contract, write one failing test, see it fail as in step 4,
   then write the smallest code that passes it. The test of step 4 is the
   failing test of its own step.
6. Check that each lasting thing is in its place: the rule and its reason
   in `CLAUDE.md`, the examples in tests, a new term of the domain in
   `LANGUAGE.md`, the interface in `api/openapi.yaml`, and each text that a
   person reads in both catalogs of `web/src/messages`.
7. Run `make check`. Repair what your change caused, and report every
   other failure to the person. When a check asks for less text in a
   context file, remove nothing and report it.
8. Report to the person: the requirement, what changed in each layer, each
   protected path you edited, and what is open. Propose a commit message
   that follows the working rules of `CLAUDE.md` and names the ID.
