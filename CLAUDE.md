# Dogear

A web application for kids who want to improve their reading.

@LANGUAGE.md

## Requirements

Each requirement is one EARS statement with an ID and a rationale. At least
one test names the ID. A changed requirement replaces the old text.

### PRIV-001 No personal details
The repository shall hold no details about real people in files or commit
messages, apart from the names and email addresses of contributors in commit
identities and the logins of code owners in `.github/CODEOWNERS`.
Rationale: the repository is public, and a pushed commit cannot be recalled.

## Decisions

- Requirements live in `CLAUDE.md` files next to the code, in tests and in
  checks. A working spec for a change is not committed. Reason: a separate
  specification drifts from the code.
- The core server returns codes and data, never display text. The browser
  app holds all user-facing text in message catalogs, one per locale.
  Reason: text is translated in one place.
- `api/openapi.yaml` is the source of truth of the HTTP interface.
  `make generate` writes the server interface and the browser app's client
  from it. Reason: the contract and the code cannot drift.
- `project/PLAN.md` lists work that is considered and not started. An entry
  leaves it in the change that builds it. Reason: a new session finds the
  open work, and the file holds nothing that is built.

## Core flows

- FLOW-001 A reader signs in, adds a book, reads, photographs a page, hands in a summary, answers the questions and sees the score.

## Working rules

- `make setup` prepares a working copy. `make check` passes before work is
  reported as done.
- Write a failing test first, then the code.
- `.claude/protected-paths.json` lists the protected paths, each with what
  it guarantees. When a test of a protected path that existed before your
  change fails, stop and report; leave the test unchanged.
- Run `make review-flags` before you propose a commit, and name each flag
  with its reason.
- A commit message follows Conventional Commits and states what changed and
  why, in terms of the product. It names no real person, device or book
  title and no personal circumstance, and does not narrate.
