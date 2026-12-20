---
description: Change or remove a requirement of a CLAUDE.md file, with the tests that carry its ID and the code. Use when the person asks to change, reword or remove a requirement, or to change a behaviour that a requirement states.
argument-hint: <ID or what the requirement governs>
---

# Requirement

Goal: a requirement changes in place. Its `CLAUDE.md` states the new rule
as the first version would, the tests that carry its ID state the new
behaviour, and the code passes them.

The requirement and the change: $ARGUMENTS

To change a requirement, take steps 1 to 8. To remove one, take steps 1
and 2 and then the last paragraph.

At every step:

- The person decides the wording and every product decision. Ask and wait.
- Before you edit a protected path (working rules of `CLAUDE.md`), say
  which path and why. The session then asks the person.
- When a test that does not carry this ID fails, and it lies under a
  protected path or in `web/flows/`, stop and report it to the person.
  Leave the test as it is.
- Add no dependency without the maintainer's approval.

Steps:

1. Find the requirement. With an ID, search the `CLAUDE.md` files for the
   heading that starts with it. Without one, search their requirements for
   what the person describes. When none or several fit, show what you
   found and ask which one is meant.
2. Search the repository for the ID. Show the person the file, the
   statement and the rationale, each test that carries the ID, and each
   other line that cites it. A Python test carries the ID in
   `@pytest.mark.requirement`, a test of the browser app and a flow test
   at the start of the title.
3. Propose the new text: one EARS statement and a line that starts with
   `Rationale:`. Wait until the person agrees with the wording.
4. Replace the statement and the rationale under the heading. The ID
   stays. The title follows the new statement. Write only what holds now:
   no word about the earlier text or about the change.
5. Change the tests that carry the ID and state the part that changes, so
   that they state the new behaviour. When none of them states it, add one
   test that does and that carries the ID. Run `make test-unit`, or
   `make test-contract` for a test in a `contract` directory. See each
   test that you changed or added fail on the behaviour that changes, not
   on a typo.
6. Write the smallest code that passes them. When the change crosses
   layers, follow `.claude/rules/feature-path.md`.
7. Bring each line of step 2 that cites the ID in agreement with the new
   statement. Run `make check`. Repair what your change caused, and report
   every other failure to the person.
8. Report to the person: the new text, the tests and the code that
   changed, each protected path you edited. Propose a commit message that
   follows the working rules of `CLAUDE.md` and names the ID.

Removal, after steps 1 and 2: tell the person that each test of step 2
loses the ID and stays, as the code does, and wait for the answer. Remove
the heading, the statement and the rationale, and the ID from each test.
Remove a test or code only where the person asks for it. Reword each line
that cites the ID. Run `make check` and report as in step 8.
