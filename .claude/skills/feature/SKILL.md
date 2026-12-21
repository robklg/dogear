---
description: Build one feature of the app on a feature branch, from a plan the person approves to an independent review. Use when the person describes a behaviour that the app does not have yet, or asks to add or build something.
argument-hint: <idea>
---

# Feature

Goal: one feature is built on a feature branch, from a plan the person
approves, and ends in an independent review. `CLAUDE.md` and the rules that
load with the files say how the work is done. This skill sets the order.

The idea: $ARGUMENTS

1. Plan mode. Call EnterPlanMode before any other work, unless the session
   is in plan mode already.
2. Plan. Explore the code. Ask the person every product decision that the
   idea leaves open. Write a plan that stands on its own, because the
   context may be cleared on approval. It holds:
   - The person's request, word for word from their message.
   - In the terms of `LANGUAGE.md`: the behaviour, each requirement it adds
     or changes, the person's decisions, and the non-goals.
   - The approach and the files to change. Mark the protected paths.
   - The test cases: each requirement and each decision, with its bounds
     and its failures. The feature is accepted when they and `make check`
     pass.
   - The base commit: the current hash of `main`.
   - Steps 4 to 6 of this skill, copied in full.
3. Approval. Call ExitPlanMode. Create no branch and edit no file until the
   person approves the plan.
4. Build. Create the branch `feature/<short-name>` from the base commit.
   Take the test cases one at a time, as the working rules of `CLAUDE.md`
   say, until `make check` passes.
5. Review. Run `git add --intent-to-add .`, so that `git diff <base commit>`
   shows the new files too. Start the `reviewer` agent as a subagent. Give
   it the person's request word for word, the plan, that `git diff` command
   and the output of `make review-flags`. Leave out what was built and why,
   so that it judges the diff independently.
6. Findings. Fix each finding and run `make check` again. When you disagree
   with a finding, bring it to the person with your reasoning.
