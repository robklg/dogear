---
description: Build one feature of the app on a feature branch, from a plan the person agrees with to a code review. Use when the person describes a behaviour that the app does not have yet, or asks to add or build something.
argument-hint: <idea>
---

# Feature

Goal: one feature is built on a feature branch, from a plan the person
agrees with, and ends in a code review. `CLAUDE.md` and the rules that load
with the files say how the work is done. This skill sets the order.

The idea: $ARGUMENTS

1. Plan. State the plan in the terms of `LANGUAGE.md`: the behaviour, each
   requirement it adds or changes, and the non-goals. Ask the person every
   product decision that the idea leaves open. Create no branch and edit no
   file until the person agrees with the plan.
2. Branch. Create the branch `feature/<short-name>` from `main`.
3. Test cases. Design the test cases from the plan: each requirement and
   each decision of step 1, with its bounds and its failures. List them
   for the person and continue without waiting. The plan answers the
   product decisions, so ask the person nothing about the test cases.
4. Build. Take the test cases one at a time, as the working rules of
   `CLAUDE.md` say.
5. Review. When `make check` passes, run `/code-review`.
